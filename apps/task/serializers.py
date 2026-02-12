# from rest_framework import serializers
# from apps.task.models import Task
# from apps.columns.models import Column
# from django.contrib.auth import get_user_model
# from rest_framework import serializers
# from apps.task.models import TaskChange
# from apps.projects.models import Project
# from apps.tags.models import Tag
# from django.utils import timezone
# from django.utils.timezone import now
# User = get_user_model()

# class UserSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = User
#         fields = ['id', 'email', 'first_name', 'last_name', 'photo']


# class TaskSerializer(serializers.ModelSerializer):
#     column_id = serializers.CharField(source='column.id', read_only=True)
#     assign = serializers.PrimaryKeyRelatedField(
#         queryset=User.objects.all(),
#         many=True,
#         required=False
#     )
#     tags = serializers.PrimaryKeyRelatedField(
#         queryset=Tag.objects.all(),
#         many=True
#     )
#     in_charge = UserSerializer(read_only=True)
#     in_charge_id = serializers.PrimaryKeyRelatedField(
#         queryset=User.objects.all(),
#         source="in_charge",
#         write_only=True
#     )

#     class Meta:
#         model = Task
#         fields = [
#             'id', 'name', 'description', 'assign',
#             'date_created', 'priority', 'status', 'position',
#             'end_date', 'start_date', 'parent' , 'open', 'duration' , 'progress' ,'column', 'column_id', 'is_evidence',
#             'tags', 'project', 'in_charge', 'in_charge_id', 'active'
#         ]

#     def update(self, instance, validated_data):
#             validated_data.pop('in_charge', None)
#             validated_data.pop('in_charge_id', None)

#             many_to_many_fields = ['tags', 'assign']

#             for attr, value in validated_data.items():
#                 if attr in many_to_many_fields:
#                     # Limpieza explícita + set (más confiable)
#                     m2m_field = getattr(instance, attr)
#                     m2m_field.clear()
#                     if value:  # evita error si value es []
#                         m2m_field.set(value)
#                 else:
#                     setattr(instance, attr, value)

#             # Recalcular active de forma segura
#             instance.active = bool(
#                 instance.end_date and instance.end_date > timezone.now()
#             )

#             # Guardar con los campos modificados
#             instance.save()

#             # Opcional: refrescar desde DB para retornar datos frescos
#             instance.refresh_from_db()

#             return instance
# class TaskChangeSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = TaskChange
#         fields = ['id', 'task', 'change_type', 'before_data', 'after_data', 'timestamp']





from rest_framework import serializers
from django.utils import timezone
from django.contrib.auth import get_user_model

from apps.task.models import Task, TaskChange
from apps.columns.models import Column
from apps.projects.models import Project
from apps.tags.models import Tag

User = get_user_model()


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
            'tags', 'project', 'in_charge', 'in_charge_id', 'active'
        ]
        read_only_fields = [
            'id', 'date_created', 'column_id', 'active', 'position'
        ]

    def create(self, validated_data):
        assign_data = validated_data.pop('assign', [])
        tags_data = validated_data.pop('tags', [])

        # Crear la tarea
        task = Task.objects.create(**validated_data)

        # Asignar relaciones ManyToMany
        if assign_data:
            task.assign.set(assign_data)
        if tags_data:
            task.tags.set(tags_data)

        # Asegurar que el responsable esté en los asignados (buena práctica)
        if task.in_charge and task.in_charge not in task.assign.all():
            task.assign.add(task.in_charge)

        # Recalcular estado active
        task.active = bool(task.end_date and task.end_date > timezone.now())
        task.save()

        return task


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

    class Meta:
        model = Task
        fields = [
            'name', 'description', 'assign', 'priority', 'status', 'position',
            'end_date', 'start_date', 'parent', 'open', 'duration',
            'progress', 'column', 'is_evidence', 'tags', 'active'
        ]
        read_only_fields = ['active']  # se recalcula automáticamente

    def update(self, instance, validated_data):
        assign_data = validated_data.pop('assign', None)
        tags_data = validated_data.pop('tags', None)

        # Actualizar campos simples
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        # Manejar ManyToMany si vinieron en el payload
        if assign_data is not None:
            instance.assign.set(assign_data)
        if tags_data is not None:
            instance.tags.set(tags_data)

        # Siempre recalcular active basado en end_date actual
        instance.active = bool(instance.end_date and instance.end_date > timezone.now())

        instance.save()
        return instance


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
            'is_evidence', 'tags', 'project', 'in_charge', 'active'
        ]


# ────────────────────────────────────────────────
# Serializer para el historial de cambios
# ────────────────────────────────────────────────
class TaskChangeSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskChange
        fields = ['id', 'task', 'change_type', 'before_data', 'after_data', 'timestamp']