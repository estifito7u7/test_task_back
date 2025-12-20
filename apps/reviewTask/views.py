# views.py
import os
from django.conf import settings
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.decorators import api_view
from django.db.models import Count
from apps.task.models import Task
from apps.reviewTask.models import ReviewTask, ReviewTaskHistory
from .serializers import (
    ReviewTaskHistorySerializer,
    TaskWithFilesSerializer,
    ReviewTaskUpdateSerializer,
)
from apps.files.models import File
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView


class TaskReviewByProjectView(APIView):
    def get(self, request, project_id):
        # Obtén todas las tareas del proyecto
        tasks = Task.objects.filter(project_id=project_id).prefetch_related("evidences__files")
        tasks_serialized = TaskWithFilesSerializer(tasks, many=True).data

        # Obtén la instancia ReviewTask para el proyecto (si existe)
        try:
            review_task = ReviewTask.objects.get(project_id=project_id)
            good_task_ids = list(review_task.good_tasks.values_list("id", flat=True))
            bad_task_ids = list(review_task.bad_tasks.values_list("id", flat=True))
        except ReviewTask.DoesNotExist:
            good_task_ids = []
            bad_task_ids = []

        return Response(
            {
                "tasks": tasks_serialized,
                "good_task_ids": good_task_ids,
                "bad_task_ids": bad_task_ids,
            },
            status=status.HTTP_200_OK,
        )



class ProjectFilesView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, project_id):
        tasks = Task.objects.filter(project_id=project_id)
        files = File.objects.filter(evidence__task__in=tasks).select_related("evidence", "evidence__task")

        result = []
        for file in files:
            result.append({
                "id": file.id,
                "file": f"{settings.SITE_DOMAIN}{file.file.url}",
                "uploaded_at": file.uploaded_at,
                "extension": os.path.splitext(file.file.name)[1].lower(),
                "task_id": file.evidence.task.id,
                "task_name": file.evidence.task.name,
                'user': {
                    'id': file.user.id if file.user else None,
                    'first_name': file.user.first_name if file.user else '',
                    'last_name': file.user.last_name if file.user else '',
                    'photo': f"{settings.SITE_DOMAIN}/media/{file.user.photo}" if file.user and file.user.photo else None,

            }
            })

        return Response(result, status=status.HTTP_200_OK)



class SaveReviewTasks(APIView):
    def post(self, request):
        serializer = ReviewTaskUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        project_id = serializer.validated_data["project_id"]
        good_task_ids = serializer.validated_data.get("good_task_ids", [])
        bad_task_ids = serializer.validated_data.get("bad_task_ids", [])

        review_task, created = ReviewTask.objects.get_or_create(project_id=project_id)

        review_task.good_tasks.set(Task.objects.filter(id__in=good_task_ids))
        review_task.bad_tasks.set(Task.objects.filter(id__in=bad_task_ids))

        return Response({"message": "Tareas guardadas correctamente"}, status=status.HTTP_200_OK)


class ReviewTaskHistoryViewSet(viewsets.ModelViewSet):
    serializer_class = ReviewTaskHistorySerializer
    queryset = ReviewTaskHistory.objects.all()
    lookup_field = "pk"

    def get_queryset(self):
        project_id = self.kwargs.get("project_id")
        if project_id is not None:
            try:
                review_task = ReviewTask.objects.get(project_id=project_id)
                return ReviewTaskHistory.objects.filter(review_task=review_task).order_by("-created_at")
            except ReviewTask.DoesNotExist:
                return ReviewTaskHistory.objects.none()
        return ReviewTaskHistory.objects.all()

    def create(self, request, *args, **kwargs):
        project_id = self.kwargs.get("project_id")
        if not project_id:
            return Response({"detail": "Project_id no proporcionado"}, status=status.HTTP_400_BAD_REQUEST)

        name = request.data.get("name")
        good_task_ids = request.data.get("good_task_ids", [])
        bad_task_ids = request.data.get("bad_task_ids", [])

        if not name:
            return Response({"detail": "El nombre es obligatorio"}, status=status.HTTP_400_BAD_REQUEST)

        review_task, _ = ReviewTask.objects.get_or_create(project_id=project_id)

        # Crear el historial y asignar tareas buenas y malas
        history = ReviewTaskHistory.objects.create(review_task=review_task, name=name)
        history.good_tasks.set(Task.objects.filter(id__in=good_task_ids))
        history.bad_tasks.set(Task.objects.filter(id__in=bad_task_ids))

        serializer = self.get_serializer(history)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        pk = kwargs.get("pk")
        try:
            history = ReviewTaskHistory.objects.get(pk=pk)
        except ReviewTaskHistory.DoesNotExist:
            return Response({"detail": "Historial no encontrado"}, status=status.HTTP_404_NOT_FOUND)

        name = request.data.get("name", history.name)
        good_task_ids = request.data.get("good_task_ids", [])
        bad_task_ids = request.data.get("bad_task_ids", [])

        history.name = name
        history.good_tasks.set(Task.objects.filter(id__in=good_task_ids))
        history.bad_tasks.set(Task.objects.filter(id__in=bad_task_ids))
        history.save()

        serializer = self.get_serializer(history)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        pk = kwargs.get("pk")
        try:
            history = ReviewTaskHistory.objects.get(pk=pk)
        except ReviewTaskHistory.DoesNotExist:
            return Response({"detail": "Historial no encontrado"}, status=status.HTTP_404_NOT_FOUND)

        history.delete()
        return Response({"message": "Historial eliminado"}, status=status.HTTP_204_NO_CONTENT)





@api_view(['GET'])
def tasks_status_summary(request, project_id):
    """
    Cuenta tareas por estado para un proyecto.
    """
    data = Task.objects.filter(project_id=project_id)\
        .values('status')\
        .annotate(count=Count('id'))\
        .order_by('status')

    result = [{'name': item['status'].replace('_', ' '), 'value': item['count']} for item in data]
    return Response(result)


@api_view(['GET'])
def tasks_priority_summary(request, project_id):
    """
    Cuenta tareas por prioridad para un proyecto.
    """
    data = Task.objects.filter(project_id=project_id)\
        .values('priority')\
        .annotate(count=Count('id'))\
        .order_by('priority')

    result = [{'name': item['priority'], 'value': item['count']} for item in data]
    return Response(result)

from django.db.models import Count
from django.db.models.functions import TruncDay, TruncWeek, TruncMonth
from rest_framework.decorators import api_view
from rest_framework.response import Response

@api_view(['GET'])
def tasks_activity_over_time(request, project_id):
    """
    Conteo de tareas creadas por día, semana o mes para un proyecto.
    Recibe query param 'interval': 'day' | 'week' | 'month' (default: 'month').
    """
    interval = request.query_params.get('interval', 'month').lower()

    if interval == 'day':
        trunc_func = TruncDay('date_created')
        date_format = '%Y-%m-%d'
    elif interval == 'week':
        trunc_func = TruncWeek('date_created')
        # Para semana usamos año-semana, pero trunc devuelve fecha inicio de semana
        date_format = '%Y-%m-%d'
    else:
        trunc_func = TruncMonth('date_created')
        date_format = '%Y-%m'

    data = (
        Task.objects.filter(project_id=project_id)
        .annotate(period=trunc_func)
        .values('period')
        .annotate(count=Count('id'))
        .order_by('period')
    )

    result = [
        {'date': item['period'].strftime(date_format), 'tasks': item['count']}
        for item in data if item['period'] is not None
    ]

    return Response(result)
