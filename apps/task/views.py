# from django.shortcuts import get_object_or_404
# from rest_framework import viewsets, status
# from rest_framework.response import Response
# from rest_framework.decorators import action
# from django.db import transaction
# from django.db.models import F
# import re
# from apps.task.models import Task, TaskChange
# from apps.task.serializers import TaskSerializer, TaskChangeSerializer
# from apps.evidences.models import Evidence
# from apps.columns.models import Column
# from apps.task.utils import notify_task_update, notify_project_reload


# def _serialize_task_for_change(task):
#     """Función auxiliar para serializar tarea de forma consistente"""
#     return {
#         'id': task.id,
#         'name': task.name,
#         'description': task.description or "",
#         'status': task.status,
#         'priority': task.priority,
#         'column': task.column_id,
#         'column_name': task.column.name if task.column else None,
#         'position': task.position,
#         'start_date': task.start_date.isoformat() if task.start_date else None,
#         'end_date': task.end_date.isoformat() if task.end_date else None,
#         'in_charge': {
#             'id': task.in_charge.id,
#             'first_name': task.in_charge.first_name,
#             'last_name': task.in_charge.last_name,
#             'email': task.in_charge.email,
#         } if task.in_charge else None,
#     }


# class TaskViewSet(viewsets.ModelViewSet):
#     queryset = Task.objects.order_by('column_id', 'position')
#     serializer_class = TaskSerializer

#     def destroy(self, request, *args, **kwargs):
#         task = self.get_object()
#         project_id = task.column.project.id
#         before_data = _serialize_task_for_change(task)

#         with transaction.atomic():
#             # 1. Primero creamos el registro de borrado (aún existe la tarea)
#             TaskChange.objects.create(
#                 task=task,                    # aún existe
#                 change_type="delete",
#                 before_data=before_data,
#                 after_data={},
#             )

#             # 2. Ahora sí borramos la tarea
#             task.delete()

#             # 3. Notificamos
#             notify_project_reload(project_id)

#         return Response(status=status.HTTP_204_NO_CONTENT)
    
#     def create(self, request, *args, **kwargs):
#         serializer = self.get_serializer(data=request.data)
#         serializer.is_valid(raise_exception=True)

#         with transaction.atomic():
#             self.perform_create(serializer)
#             task = serializer.instance

#             after_data = _serialize_task_for_change(task)

#             TaskChange.objects.create(
#                 task=task,
#                 change_type="create",
#                 before_data={},
#                 after_data=after_data,
#             )

#             notify_task_update(task)
#             notify_project_reload(task.column.project.id)

#         return Response(serializer.data, status=status.HTTP_201_CREATED)

#     def update(self, request, *args, **kwargs):
#         task = self.get_object()
#         before_data = _serialize_task_for_change(task)

#         serializer = self.get_serializer(task, data=request.data, partial=True)
#         serializer.is_valid(raise_exception=True)

#         with transaction.atomic():
#             original_status = task.status
#             self.perform_update(serializer)
#             task.refresh_from_db()

#             # Lógica automática de columnas según estado
#             columns = Column.objects.filter(project=task.column.project).order_by('id')
#             first_column = columns.first()
#             last_column = columns.last()

#             if task.status == "Created" and original_status != "Created" and first_column:
#                 task.column = first_column
#                 task.position = Task.objects.filter(column=first_column).count()
#                 task.save(update_fields=['column', 'position'])

#             elif task.status == "Completed" and original_status != "Completed" and last_column:
#                 task.column = last_column
#                 task.position = Task.objects.filter(column=last_column).count()
#                 task.save(update_fields=['column', 'position'])

#             after_data = _serialize_task_for_change(task)

#             TaskChange.objects.create(
#                 task=task,
#                 change_type="edit",
#                 before_data=before_data,
#                 after_data=after_data,
#             )

#             notify_task_update(task)
#             notify_project_reload(task.column.project.id)

#         return Response(TaskSerializer(task).data, status=status.HTTP_200_OK)

#     @action(detail=True, methods=['patch'])
#     def move(self, request, pk=None):
#         task = self.get_object()
#         try:
#             new_column_id = int(request.data.get('column'))
#             new_position = int(request.data.get('position'))
#         except (TypeError, ValueError):
#             return Response({'error': 'column y position deben ser números'}, status=status.HTTP_400_BAD_REQUEST)

#         before_data = _serialize_task_for_change(task)
#         old_column_id = task.column_id

#         columns = Column.objects.filter(project=task.column.project).order_by('id')
#         first_column = columns.first()
#         last_column = columns.last()

#         with transaction.atomic():
#             # Reordenar posiciones
#             if old_column_id == new_column_id:
#                 if task.position < new_position:
#                     Task.objects.filter(
#                         column_id=new_column_id,
#                         position__gt=task.position,
#                         position__lte=new_position
#                     ).update(position=F('position') - 1)
#                 elif task.position > new_position:
#                     Task.objects.filter(
#                         column_id=new_column_id,
#                         position__gte=new_position,
#                         position__lt=task.position
#                     ).update(position=F('position') + 1)
#             else:
#                 Task.objects.filter(column_id=old_column_id, position__gt=task.position).update(position=F('position') - 1)
#                 Task.objects.filter(column_id=new_column_id, position__gte=new_position).update(position=F('position') + 1)

#             task.column_id = new_column_id
#             task.position = new_position

#             # Actualizar estado según columna
#             if first_column and first_column.id == new_column_id:
#                 task.status = 'Created'
#             elif last_column and last_column.id == new_column_id:
#                 task.status = 'Completed'
#             else:
#                 task.status = 'In_Progress'

#             task.save(update_fields=['column_id', 'position', 'status'])

#             after_data = _serialize_task_for_change(task)

#             TaskChange.objects.create(
#                 task=task,
#                 change_type="move",
#                 before_data=before_data,
#                 after_data=after_data,
#             )

#             notify_task_update(task)
#             notify_project_reload(task.column.project.id)

#         return Response(TaskSerializer(task).data, status=status.HTTP_200_OK)
#     @action(detail=True, methods=['post'])
#     def duplicate(self, request, pk=None):
#         task = self.get_object()
#         before_data = _serialize_task_for_change(task)

#         # --- Generar nombre inteligente: "Tarea - copy1", "Tarea - copy2", etc. ---
#         base_name = task.name.strip()
#         # Detectar si ya termina en " - copyN"
#         match = re.match(r"^(.*)\s*-\s*copy(\d+)$", base_name, re.IGNORECASE)
#         if match:
#             real_base = match.group(1).strip()
#         else:
#             real_base = base_name

#         # Buscar el mayor número de copia existente
#         copies = Task.objects.filter(
#             column=task.column,
#             name__iregex=rf'^{re.escape(real_base)}\s*-\s*copy\d+$'
#         )
#         max_num = 0
#         for t in copies:
#             m = re.search(r'copy(\d+)', t.name, re.IGNORECASE)
#             if m:
#                 max_num = max(max_num, int(m.group(1)))
#         new_name = f"{real_base} - copy{max_num + 1}"

#         # Posición al final de la columna
#         last_task = Task.objects.filter(column=task.column).order_by('-position').first()
#         new_position = (last_task.position + 1) if last_task else 1

#         with transaction.atomic():
#             new_task = Task.objects.create(
#                 name=new_name,
#                 column=task.column,
#                 position=new_position,
#                 description=task.description,
#                 project=task.project,
#                 start_date=task.start_date,
#                 end_date=task.end_date,
#                 priority=task.priority,
#                 status=task.status,
#                 content=task.content,
#                 in_charge=task.in_charge,
#                 is_evidence=task.is_evidence,
#             )
#             # Copiar relaciones many-to-many
#             new_task.assign.set(task.assign.all())
#             new_task.tags.set(task.tags.all())

#             # --- Registro del cambio ---
#             after_data = _serialize_task_for_change(new_task)
#             # Opcional: agregar info extra para que el frontend sepa qué tarea se creó
#             after_data.update({
#                 "duplicated_from_id": task.id,
#                 "duplicated_from_name": task.name,
#             })

#             TaskChange.objects.create(
#                 task=task,                    # tarea original
#                 change_type="duplicate",
#                 before_data=before_data,
#                 after_data=after_data,        # aquí ya sabes qué tarea se creó
#             )

#             # Notificaciones
#             notify_task_update(task)
#             notify_task_update(new_task)
#             notify_project_reload(task.column.project.id)

#         return Response(TaskSerializer(new_task).data, status=status.HTTP_201_CREATED)

#     @action(detail=True, methods=['patch'])
#     def move_project(self, request, pk=None):
#         task = self.get_object()
#         new_column_id = request.data.get('column')
#         if not new_column_id:
#             return Response({'error': 'Falta el campo "column"'}, status=status.HTTP_400_BAD_REQUEST)

#         try:
#             new_column = Column.objects.get(id=new_column_id)
#         except Column.DoesNotExist:
#             return Response({'error': 'Columna no encontrada'}, status=status.HTTP_404_NOT_FOUND)

#         before_data = _serialize_task_for_change(task)
#         old_project_id = task.project.id

#         last_task = Task.objects.filter(column=new_column).order_by('-position').first()
#         new_position = (last_task.position + 1) if last_task else 1

#         with transaction.atomic():
#             task.column = new_column
#             task.project = new_column.project
#             task.position = new_position
#             task.status = 'Created'
#             task.save(update_fields=['column', 'project', 'position', 'status'])

#             after_data = _serialize_task_for_change(task)

#             TaskChange.objects.create(
#                 task=task,
#                 change_type="move_project",
#                 before_data=before_data,
#                 after_data=after_data,
#             )

#             notify_task_update(task)
#             if old_project_id != task.project.id:
#                 notify_project_reload(old_project_id)
#             notify_project_reload(task.project.id)

#         return Response(TaskSerializer(task).data, status=status.HTTP_200_OK)

#     @action(detail=True, methods=['get'])
#     def history(self, request, pk=None):
#         task = self.get_object()
#         changes = TaskChange.objects.filter(task=task).order_by('timestamp')  # Más antigua primero
#         serializer = TaskChangeSerializer(changes, many=True)
#         return Response(serializer.data)

#     @action(detail=True, methods=['patch'])
#     def toggle_is_evidence(self, request, pk=None):
#         task = get_object_or_404(Task, pk=pk)
#         is_evidence = request.data.get('is_evidence')

#         if is_evidence is None:
#             return Response({'error': 'Campo is_evidence requerido'}, status=status.HTTP_400_BAD_REQUEST)

#         is_evidence = str(is_evidence).lower() in ('true', '1', 'yes', 'on')

#         before_data = _serialize_task_for_change(task)

#         task.is_evidence = is_evidence
#         task.save(update_fields=['is_evidence'])

#         after_data = _serialize_task_for_change(task)

#         TaskChange.objects.create(
#             task=task,
#             change_type="toggle_evidence",
#             before_data=before_data,
#             after_data=after_data,
#         )

#         if not is_evidence:
#             Evidence.objects.filter(task=task).delete()

#         notify_task_update(task)
#         notify_project_reload(task.column.project.id)

#         return Response({
#             'message': 'Actualizado correctamente',
#             'is_evidence': task.is_evidence
#         })



from django.shortcuts import get_object_or_404
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action
from django.db import transaction
from django.db.models import F
import re
from django.utils import timezone

from apps.task.models import Task, TaskChange
from apps.task.serializers import (
    TaskCreateSerializer,
    TaskUpdateSerializer,
    TaskReadSerializer,
    TaskChangeSerializer
)
from apps.evidences.models import Evidence
from apps.columns.models import Column
from apps.task.utils import notify_task_update, notify_project_reload


def _serialize_task_for_change(task):
    """Create a JSON-safe snapshot with readable values for task history."""
    return {
        'id': task.id,
        'name': task.name,
        'description': task.description or "",
        'content': task.content or "",
        'status': task.status,
        'priority': task.priority,
        'column': task.column_id,
        'column_name': task.column.name if task.column else None,
        'position': task.position,
        'start_date': task.start_date.isoformat() if task.start_date else None,
        'end_date': task.end_date.isoformat() if task.end_date else None,
        'date_created': task.date_created.isoformat() if task.date_created else None,
        'duration': task.duration,
        'progress': task.progress,
        'is_evidence': task.is_evidence,
        'active': task.active,
        'open': task.open,
        'project': task.project_id,
        'project_name': task.project.name if task.project else None,
        'parent': {
            'id': task.parent_id,
            'name': task.parent.name,
        } if task.parent else None,
        'in_charge': {
            'id': task.in_charge.id,
            'first_name': task.in_charge.first_name,
            'last_name': task.in_charge.last_name,
            'email': task.in_charge.email,
        } if task.in_charge else None,
        'assign': list(task.assign.order_by('id').values(
            'id', 'first_name', 'last_name', 'email',
        )),
        'tags': list(task.tags.order_by('id').values('id', 'name', 'color')),
        'dependencies': list(
            task.dependencies.order_by('id').values('id', 'name', 'status'),
        ),
    }


class TaskViewSet(viewsets.ModelViewSet):
    queryset = Task.objects.order_by('column_id', 'position')

    def get_queryset(self):
        from apps.projects.access import accessible_projects
        return super().get_queryset().filter(project__in=accessible_projects(self.request.user))

    @action(detail=False, methods=['get'], url_path='my-tasks')
    def my_tasks(self, request):
        from .serializers import MyTaskFiltersSerializer, MyTaskSerializer
        from .selectors import assigned_tasks, filter_assigned_tasks, assigned_task_summary
        from .pagination import MyTasksPagination

        filters = MyTaskFiltersSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        now = timezone.now()
        base = assigned_tasks(request.user)
        summary = assigned_task_summary(base, now)
        projects = list(base.order_by('project__name', 'project_id').values('project_id', 'project__name').distinct())
        queryset = filter_assigned_tasks(base, filters.validated_data, now)
        paginator = MyTasksPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = MyTaskSerializer(page, many=True, context={**self.get_serializer_context(), 'now': now})
        response = paginator.get_paginated_response(serializer.data)
        response.data['summary'] = summary
        response.data['projects'] = [{'id': item['project_id'], 'name': item['project__name']} for item in projects]
        return response

    
    def get_serializer_class(self):
        """
        Selecciona el serializer según la acción:
        - create → TaskCreateSerializer (permite in_charge)
        - update/partial_update → TaskUpdateSerializer (sin in_charge)
        - list/retrieve → TaskReadSerializer (lectura completa)
        """
        if self.action == 'create':
            return TaskCreateSerializer
        elif self.action in ['update', 'partial_update', 'move', 'move_project', 'toggle_is_evidence']:
            return TaskUpdateSerializer
        elif self.action in ['list', 'retrieve', 'history', 'duplicate']:
            return TaskReadSerializer
        return TaskReadSerializer  # fallback seguro

    def destroy(self, request, *args, **kwargs):
        task = self.get_object()
        project_id = task.column.project.id
        before_data = _serialize_task_for_change(task)

        with transaction.atomic():
            # 1. Registrar borrado
            TaskChange.objects.create(
                task=task,
                change_type="delete",
                before_data=before_data,
                after_data={},
            )
            # 2. Borrar tarea
            task.delete()

        notify_project_reload(project_id)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            self.perform_create(serializer)
            task = serializer.instance
            after_data = _serialize_task_for_change(task)

            TaskChange.objects.create(
                task=task,
                change_type="create",
                before_data={},
                after_data=after_data,
            )

        notify_task_update(task)
        from apps.notifications.events import notify_task_assignments
        notify_task_assignments(task, request.user)
        notify_project_reload(task.column.project.id)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        task = self.get_object()
        previous_assignees = set(task.assign.values_list('id', flat=True))
        if task.in_charge_id:
            previous_assignees.add(task.in_charge_id)
        before_data = _serialize_task_for_change(task)

        serializer = self.get_serializer(task, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            original_status = task.status
            self.perform_update(serializer)
            task.refresh_from_db()

            # Lógica automática de columnas según estado
            columns = Column.objects.filter(project=task.column.project).order_by('id')
            first_column = columns.first()
            last_column = columns.last()

            if task.status == "Created" and original_status != "Created" and first_column:
                task.column = first_column
                task.position = Task.objects.filter(column=first_column).count()
                task.save(update_fields=['column', 'position'])
            elif task.status == "Completed" and original_status != "Completed" and last_column:
                task.column = last_column
                task.position = Task.objects.filter(column=last_column).count()
                task.save(update_fields=['column', 'position'])

            after_data = _serialize_task_for_change(task)

            TaskChange.objects.create(
                task=task,
                change_type="edit",
                before_data=before_data,
                after_data=after_data,
            )

        notify_task_update(task)
        from apps.notifications.events import notify_task_assignments
        notify_task_assignments(task, request.user, previous_assignees)
        notify_project_reload(task.column.project.id)
        return Response(TaskReadSerializer(task).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['patch'])
    def move(self, request, pk=None):
        task = self.get_object()
        try:
            new_column_id = int(request.data.get('column'))
            new_position = int(request.data.get('position'))
        except (TypeError, ValueError):
            return Response({'error': 'column y position deben ser números'}, status=status.HTTP_400_BAD_REQUEST)

        if not Column.objects.filter(pk=new_column_id, project_id=task.project_id).exists():
            return Response({'error': 'La columna no pertenece a este proyecto'}, status=status.HTTP_400_BAD_REQUEST)

        before_data = _serialize_task_for_change(task)

        columns = Column.objects.filter(project=task.column.project).order_by('id')
        first_column = columns.first()
        last_column = columns.last()
        if last_column and last_column.id == new_column_id:
            blockers = task.dependencies.exclude(status=Task.COMPLETED)
            if blockers.exists():
                blocker_ids = list(blockers.values_list('id', flat=True))
                return Response(
                    {
                        'error': (
                            'No puedes mover la tarea a completadas porque tiene '
                            f'dependencias pendientes: {blocker_ids}'
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

        with transaction.atomic():
            from .services import reposition_task
            reposition_task(
                task, new_column_id, new_position,
                first_column.id if first_column else None,
                last_column.id if last_column else None,
            )
            after_data = _serialize_task_for_change(task)

            TaskChange.objects.create(
                task=task,
                change_type="move",
                before_data=before_data,
                after_data=after_data,
            )

        notify_task_update(task)
        notify_project_reload(task.column.project.id)
        return Response(TaskReadSerializer(task).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'])
    def duplicate(self, request, pk=None):
        task = self.get_object()
        before_data = _serialize_task_for_change(task)

        # Generar nombre inteligente para la copia
        base_name = task.name.strip()
        match = re.match(r"^(.*)\s*-\s*copy(\d+)$", base_name, re.IGNORECASE)
        real_base = match.group(1).strip() if match else base_name

        copies = Task.objects.filter(
            column=task.column,
            name__iregex=rf'^{re.escape(real_base)}\s*-\s*copy\d+$'
        )
        max_num = 0
        for t in copies:
            m = re.search(r'copy(\d+)', t.name, re.IGNORECASE)
            if m:
                max_num = max(max_num, int(m.group(1)))

        new_name = f"{real_base} - copy{max_num + 1}"

        # Posición al final de la columna
        last_task = Task.objects.filter(column=task.column).order_by('-position').first()
        new_position = (last_task.position + 1) if last_task else 1

        with transaction.atomic():
            new_task = Task.objects.create(
                name=new_name,
                column=task.column,
                position=new_position,
                description=task.description,
                project=task.project,
                start_date=task.start_date,
                end_date=task.end_date,
                priority=task.priority,
                status=task.status,
                content=getattr(task, 'content', None),  # si existe
                in_charge=task.in_charge,
                is_evidence=task.is_evidence,
            )

            # Copiar relaciones
            new_task.assign.set(task.assign.all())
            new_task.tags.set(task.tags.all())

            after_data = _serialize_task_for_change(new_task)
            after_data.update({
                "duplicated_from_id": task.id,
                "duplicated_from_name": task.name,
            })

            TaskChange.objects.create(
                task=task,  # registramos en la original
                change_type="duplicate",
                before_data=before_data,
                after_data=after_data,
            )

        notify_task_update(task)
        notify_task_update(new_task)
        notify_project_reload(task.column.project.id)

        return Response(TaskReadSerializer(new_task).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['patch'])
    def move_project(self, request, pk=None):
        task = self.get_object()
        from apps.projects.access import accessible_projects
        new_column_id = request.data.get('column')
        if not new_column_id:
            return Response({'error': 'Falta el campo "column"'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            new_column = Column.objects.get(id=new_column_id, project__in=accessible_projects(request.user))
        except Column.DoesNotExist:
            return Response({'error': 'Columna no encontrada'}, status=status.HTTP_404_NOT_FOUND)

        before_data = _serialize_task_for_change(task)
        old_project_id = task.project.id

        last_task = Task.objects.filter(column=new_column).order_by('-position').first()
        new_position = (last_task.position + 1) if last_task else 1

        with transaction.atomic():
            task.column = new_column
            task.project = new_column.project
            task.position = new_position
            task.status = 'Created'
            task.save(update_fields=['column', 'project', 'position', 'status'])

            after_data = _serialize_task_for_change(task)

            TaskChange.objects.create(
                task=task,
                change_type="move_project",
                before_data=before_data,
                after_data=after_data,
            )

        notify_task_update(task)
        if old_project_id != task.project.id:
            notify_project_reload(old_project_id)
        notify_project_reload(task.project.id)

        return Response(TaskReadSerializer(task).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'])
    def history(self, request, pk=None):
        task = self.get_object()
        changes = TaskChange.objects.filter(task=task).order_by('timestamp')
        serializer = TaskChangeSerializer(changes, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['patch'])
    def toggle_is_evidence(self, request, pk=None):
        task = self.get_object()
        is_evidence = request.data.get('is_evidence')
        if is_evidence is None:
            return Response({'error': 'Campo is_evidence requerido'}, status=status.HTTP_400_BAD_REQUEST)

        is_evidence = str(is_evidence).lower() in ('true', '1', 'yes', 'on')

        before_data = _serialize_task_for_change(task)
        task.is_evidence = is_evidence
        task.save(update_fields=['is_evidence'])

        after_data = _serialize_task_for_change(task)

        with transaction.atomic():
            TaskChange.objects.create(
                task=task,
                change_type="toggle_evidence",
                before_data=before_data,
                after_data=after_data,
            )
            if not is_evidence:
                Evidence.objects.filter(task=task).delete()

        notify_task_update(task)
        notify_project_reload(task.column.project.id)

        return Response({
            'message': 'Actualizado correctamente',
            'is_evidence': task.is_evidence
        })
