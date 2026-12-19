from rest_framework import viewsets
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404

from apps.columns.models import Column
from apps.columns.serializers import ColumnSerializer
from apps.task.models import Task
from apps.projects.models import Project
from apps.columns.utils import notify_project_reload  # Función que notifica recarga del proyecto
from apps.task.utils import notify_task_update       # Función que notifica actualización de tarea

class ColumnViewSet(viewsets.ModelViewSet):
    queryset = Column.objects.all().prefetch_related(
        Prefetch('tasks', queryset=Task.objects.order_by('position'))
    )
    serializer_class = ColumnSerializer

    def get_queryset(self):
        from apps.projects.access import accessible_projects
        return super().get_queryset().filter(project__in=accessible_projects(self.request.user))

    def perform_create(self, serializer):
        project_id = self.request.data.get('project')
        if project_id:
            project = get_object_or_404(Project, id=project_id)
            new_column = serializer.save(project=project)
        else:
            new_column = serializer.save()

        # Si la columna se creó con proyecto asociado
        if new_column.project:
            columns = Column.objects.filter(project=new_column.project).order_by('id')

            if columns.count() > 1:
                penultimate_column = columns[columns.count() - 2]
                tasks_to_move = Task.objects.filter(column=penultimate_column)

                if tasks_to_move.exists():
                    current_position = Task.objects.filter(column=new_column).count()
                    for i, task in enumerate(tasks_to_move):
                        task.column = new_column
                        task.position = current_position + i
                        task.save(update_fields=['column', 'position'])
                        notify_task_update(task)  # Notificar cada tarea actualizada

            notify_project_reload(new_column.project.id)  # Notificar recarga proyecto

    def perform_update(self, serializer):
        column = serializer.save()
        if column.project:
            for task in column.tasks.all():
                notify_task_update(task)  # Notificar actualización de cada tarea en columna
            notify_project_reload(column.project.id)  # Notificar recarga proyecto

    def perform_destroy(self, instance):
        project_id = instance.project.id if instance.project else None
        tasks = list(instance.tasks.all())  # Copiar tareas para notificar antes de eliminar
        instance.delete()
        for task in tasks:
            notify_task_update(task)  # Notificar tareas afectadas
        if project_id:
            notify_project_reload(project_id)  # Notificar recarga proyecto
