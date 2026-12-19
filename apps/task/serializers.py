from rest_framework import serializers
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework.exceptions import ValidationError

from apps.task.models import Task, TaskChange
from apps.columns.models import Column
from apps.projects.models import Project
from apps.tags.models import Tag
from apps.projects.access import require_project_access


def validate_task_relations(user, attrs, project):
    require_project_access(user, project)
    column = attrs.get('column')
    if column and column.project_id != project.pk:
        raise ValidationError({'column': 'La columna debe pertenecer al proyecto.'})
    for field in ('tags', 'dependencies'):
        invalid = [item.pk for item in attrs.get(field, []) if item.project_id != project.pk]
        if invalid:
            raise ValidationError({field: f'Elementos de otro proyecto: {invalid}'})
    parent = attrs.get('parent')
    if parent and parent.project_id != project.pk:
        raise ValidationError({'parent': 'La tarea padre debe pertenecer al proyecto.'})

User = get_user_model()


def _would_create_cycle(task, dependencies):
    """
    Detecta ciclos del tipo A -> ... -> B y luego B -> A.
    """
    if not task or not task.pk:
        return False

    task_id = task.id
    stack = [dep.id for dep in dependencies if dep.id]
    visited = set()

    while stack:
        current_id = stack.pop()
        if current_id == task_id:
            return True
        if current_id in visited:
            continue
        visited.add(current_id)
        next_ids = Task.objects.filter(id=current_id).values_list('dependencies__id', flat=True)
        stack.extend(dep_id for dep_id in next_ids if dep_id is not None)

    return False


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'photo']


# ────────────────────────────────────────────────
# Serializer para CREACIÓN (POST)
# ────────────────────────────────────────────────
class TaskCreateSerializer(serializers.ModelSerializer):
    """
    Serializer exclusivo para crear nuevas tareas.
    Permite establecer el responsable (in_charge).
    """
    column_id = serializers.CharField(source='column.id', read_only=True)
    
    assign = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        many=True,
        required=False
    )
    
    tags = serializers.PrimaryKeyRelatedField(
        queryset=Tag.objects.all(),
        many=True,
        required=False
    )
    dependencies = serializers.PrimaryKeyRelatedField(
        queryset=Task.objects.all(),
        many=True,
        required=False
    )
    duration = serializers.IntegerField(min_value=1, required=False)
    progress = serializers.FloatField(min_value=0, max_value=100, required=False)
    
    in_charge = UserSerializer(read_only=True)
    in_charge_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        source='in_charge',
        write_only=True,
        default=serializers.CurrentUserDefault()  # Auto-asigna al usuario autenticado
    )

    class Meta:
        model = Task
        fields = [
            'id', 'name', 'description', 'assign',
            'date_created', 'priority', 'status', 'position',
            'end_date', 'start_date', 'parent', 'open', 'duration',
            'progress', 'column', 'column_id', 'is_evidence',
            'tags', 'project', 'in_charge', 'in_charge_id', 'active',
            'dependencies'
        ]
        read_only_fields = [
            'id', 'date_created', 'column_id', 'active', 'position'
        ]

    def create(self, validated_data):
        assign_data = validated_data.pop('assign', [])
        tags_data = validated_data.pop('tags', [])
        dependencies_data = validated_data.pop('dependencies', [])

        # Crear la tarea
        task = Task.objects.create(**validated_data)

        # Asignar relaciones ManyToMany
        if assign_data:
            task.assign.set(assign_data)
        if tags_data:
            task.tags.set(tags_data)
        if dependencies_data:
            task.dependencies.set(dependencies_data)

        # Asegurar que el responsable esté en los asignados (buena práctica)
        if task.in_charge and task.in_charge not in task.assign.all():
            task.assign.add(task.in_charge)

        # Recalcular estado active
        task.active = bool(task.end_date and task.end_date > timezone.now())
        task.save()

        return task

    def validate(self, attrs):
        dependencies = attrs.get('dependencies', [])
        project = attrs.get('project')
        if project is not None:
            validate_task_relations(self.context['request'].user, attrs, project)
        target_status = attrs.get('status', Task.CREATED)

        if project and dependencies:
            invalid_dependencies = [dep.id for dep in dependencies if dep.project_id != project.id]
            if invalid_dependencies:
                raise ValidationError({
                    'dependencies': (
                        'Todas las dependencias deben pertenecer al mismo proyecto '
                        f'que la tarea. IDs inválidos: {invalid_dependencies}'
                    )
                })

        blockers = [dep.id for dep in dependencies if dep.status != Task.COMPLETED]
        if target_status == Task.COMPLETED and blockers:
            raise ValidationError({
                'status': (
                    'No puedes completar esta tarea porque tiene dependencias pendientes. '
                    f'IDs bloqueantes: {blockers}'
                )
            })
        return attrs


# ────────────────────────────────────────────────
# Serializer para ACTUALIZACIÓN (PUT / PATCH)
# ────────────────────────────────────────────────
class TaskUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer exclusivo para actualizar tareas existentes.
    NO permite modificar in_charge ni project.
    """
    assign = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        many=True,
        required=False
    )
    
    tags = serializers.PrimaryKeyRelatedField(
        queryset=Tag.objects.all(),
        many=True,
        required=False
    )
    dependencies = serializers.PrimaryKeyRelatedField(
        queryset=Task.objects.all(),
        many=True,
        required=False
    )
    duration = serializers.IntegerField(min_value=1, required=False)
    progress = serializers.FloatField(min_value=0, max_value=100, required=False)

    class Meta:
        model = Task
        fields = [
            'name', 'description', 'assign', 'priority', 'status', 'position',
            'end_date', 'start_date', 'parent', 'open', 'duration',
            'progress', 'column', 'is_evidence', 'tags', 'active',
            'dependencies'
        ]
        read_only_fields = ['active']  # se recalcula automáticamente

    def update(self, instance, validated_data):
        assign_data = validated_data.pop('assign', None)
        tags_data = validated_data.pop('tags', None)
        dependencies_data = validated_data.pop('dependencies', None)

        # Actualizar campos simples
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        # Manejar ManyToMany si vinieron en el payload
        if assign_data is not None:
            instance.assign.set(assign_data)
        if tags_data is not None:
            instance.tags.set(tags_data)
        if dependencies_data is not None:
            instance.dependencies.set(dependencies_data)

        # Siempre recalcular active basado en end_date actual
        instance.active = bool(instance.end_date and instance.end_date > timezone.now())

        instance.save()
        return instance

    def validate(self, attrs):
        dependencies = attrs.get('dependencies')
        project = self.instance.project
        validate_task_relations(self.context['request'].user, attrs, project)

        if dependencies is not None:
            if any(dep.id == self.instance.id for dep in dependencies):
                raise ValidationError({'dependencies': 'Una tarea no puede depender de sí misma.'})

            invalid_dependencies = [dep.id for dep in dependencies if dep.project_id != project.id]
            if invalid_dependencies:
                raise ValidationError({
                    'dependencies': (
                        'Todas las dependencias deben pertenecer al mismo proyecto '
                        f'que la tarea. IDs inválidos: {invalid_dependencies}'
                    )
                })

            if _would_create_cycle(self.instance, dependencies):
                raise ValidationError({'dependencies': 'La relación generaría un ciclo de dependencias.'})

        target_status = attrs.get('status', self.instance.status)
        if dependencies is not None:
            blocker_ids = [dep.id for dep in dependencies if dep.status != Task.COMPLETED]
        else:
            blocker_ids = list(
                self.instance.dependencies.exclude(status=Task.COMPLETED).values_list('id', flat=True)
            )

        if target_status == Task.COMPLETED and blocker_ids:
            raise ValidationError({
                'status': (
                    'No puedes completar esta tarea porque tiene dependencias pendientes. '
                    f'IDs bloqueantes: {blocker_ids}'
                )
            })

        return attrs


# ────────────────────────────────────────────────
# Serializer para LECTURA (list, retrieve, etc.)
# ────────────────────────────────────────────────
class TaskReadSerializer(serializers.ModelSerializer):
    """
    Serializer para respuestas de lectura (detalle y listas).
    Incluye datos expandidos de relaciones.
    """
    in_charge = UserSerializer(read_only=True)
    column_id = serializers.CharField(source='column.id', read_only=True)
    # Si necesitas expandir assign o tags también, puedes agregar:
    # assign = UserSerializer(many=True, read_only=True)
    # tags = TagSerializer(many=True, read_only=True)

    class Meta:
        model = Task
        fields = [
            'id', 'name', 'description', 'assign', 'date_created',
            'priority', 'status', 'position', 'end_date', 'start_date',
            'parent', 'open', 'duration', 'progress', 'column', 'column_id',
            'is_evidence', 'tags', 'project', 'in_charge', 'active',
            'dependencies'
        ]


# ────────────────────────────────────────────────
# Serializer para el historial de cambios
# ────────────────────────────────────────────────
class TaskChangeSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskChange
        fields = ['id', 'task', 'change_type', 'before_data', 'after_data', 'timestamp']


class MyTaskFiltersSerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True, max_length=200)
    status = serializers.ChoiceField(choices=Task.STATUS_CHOICES, required=False, allow_blank=True)
    priority = serializers.ChoiceField(choices=Task.PRIORITY_CHOICES, required=False, allow_blank=True)
    project = serializers.IntegerField(required=False, min_value=1)
    due = serializers.ChoiceField(choices=['', 'overdue', 'today', 'week'], required=False)
    ordering = serializers.ChoiceField(choices=['due', 'priority', 'newest', 'name'], required=False)


class MyTaskSerializer(TaskReadSerializer):
    projectName = serializers.CharField(source='project.name', read_only=True)
    columnName = serializers.CharField(source='column.name', read_only=True)
    isOverdue = serializers.SerializerMethodField()

    class Meta(TaskReadSerializer.Meta):
        fields = [*TaskReadSerializer.Meta.fields, 'projectName', 'columnName', 'isOverdue']

    def get_isOverdue(self, task):
        return bool(task.end_date and task.status != Task.COMPLETED and task.end_date < self.context['now'])
