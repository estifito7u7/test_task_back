# views.py
import os
from collections import Counter

from django.conf import settings
from django.db.models import Count
from django.db.models.functions import TruncDay, TruncWeek, TruncMonth
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import viewsets, status
from rest_framework.decorators import api_view
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.files.models import File
from apps.projects.models import Project
from apps.reviewTask.models import ReviewTask, ReviewTaskHistory
from apps.task.models import Task, TaskChange

from .pdf_report import build_project_review_pdf
from .serializers import (
    ReviewTaskHistorySerializer,
    TaskWithFilesSerializer,
    ReviewTaskUpdateSerializer,
)


def _format_datetime(value) -> str:
    if value is None:
        return "No definido"
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M")


def _user_name(user) -> str:
    if user is None:
        return "Sin responsable"
    full_name = f"{user.first_name or ''} {user.last_name or ''}".strip()
    return full_name or user.email or f"Usuario {user.id}"


def _task_status_label(status_value: str) -> str:
    mapping = {
        Task.CREATED: "Creada",
        Task.IN_PROGRESS: "En progreso",
        Task.COMPLETED: "Completada",
    }
    return mapping.get(status_value, status_value or "Sin estado")


def _change_type_label(change_type: str) -> str:
    mapping = {
        "create": "Creacion",
        "edit": "Edicion",
        "delete": "Eliminacion",
        "move": "Movimiento",
        "duplicate": "Duplicado",
        "move_project": "Movimiento de proyecto",
        "toggle_evidence": "Cambio de evidencia",
    }
    return mapping.get(change_type, (change_type or "Cambio").replace("_", " ").title())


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



class ProjectReviewReportPdfView(APIView):
    def get(self, request, project_id):
        project = get_object_or_404(
            Project.objects.select_related("in_charge", "template").prefetch_related("assign", "project_tags"),
            id=project_id,
        )

        has_access = (
            project.in_charge_id == request.user.id
            or project.assign.filter(id=request.user.id).exists()
        )
        if not has_access:
            return Response(
                {"detail": "No tienes permisos para descargar este reporte."},
                status=status.HTTP_403_FORBIDDEN,
            )

        tasks = list(
            Task.objects.filter(project_id=project_id)
            .select_related("in_charge", "column")
            .order_by("column_id", "position", "id")
        )

        review = (
            ReviewTask.objects.filter(project_id=project_id)
            .prefetch_related("good_tasks", "bad_tasks")
            .first()
        )
        good_ids = set(review.good_tasks.values_list("id", flat=True)) if review else set()
        bad_ids = set(review.bad_tasks.values_list("id", flat=True)) if review else set()

        completed_ids = {task.id for task in tasks if task.status == Task.COMPLETED}
        review_pending_ids = completed_ids - good_ids - bad_ids
        is_approvable = bool(completed_ids) and not bad_ids and not review_pending_ids

        status_counter = Counter(task.status for task in tasks)
        priority_counter = Counter(task.priority for task in tasks)
        completed_count = status_counter.get(Task.COMPLETED, 0)
        total_tasks = len(tasks)
        completion_percentage = round((completed_count / total_tasks) * 100, 1) if total_tasks else 0.0

        team_members = [_user_name(user) for user in project.assign.all()]
        tags = [tag.name for tag in project.project_tags.all()]
        template_name = project.template.name if project.template else "Sin plantilla"

        project_meta_lines = [
            f"Codigo del proyecto: {project.code or 'Sin codigo'}",
            f"Nombre: {project.name}",
            f"Descripcion: {project.description or 'Sin descripcion'}",
            f"Responsable principal: {_user_name(project.in_charge)}",
            f"Fecha de inicio: {_format_datetime(project.start_date)}",
            f"Fecha de fin: {_format_datetime(project.end_date)}",
            f"Creado el: {_format_datetime(project.date_created)}",
            f"Ultima actualizacion: {_format_datetime(project.updated_at)}",
            f"Plantilla base: {template_name}",
            f"Equipo asignado ({len(team_members)}): {', '.join(team_members) if team_members else 'Sin miembros'}",
            f"Etiquetas del proyecto: {', '.join(tags) if tags else 'Sin etiquetas'}",
        ]

        kpi_lines = [
            f"Tareas totales: {total_tasks}",
            f"Completadas: {completed_count} ({completion_percentage}%)",
            f"En progreso: {status_counter.get(Task.IN_PROGRESS, 0)}",
            f"Creadas/Pendientes: {status_counter.get(Task.CREATED, 0)}",
            f"Revision actual - Buenas: {len(good_ids)} | Observadas: {len(bad_ids)} | Pendientes de revision: {len(review_pending_ids)}",
            f"Prioridades - Alta: {priority_counter.get('High', 0)} | Media: {priority_counter.get('Medium', 0)} | Baja: {priority_counter.get('Low', 0)}",
        ]

        review_lines = []
        for task in tasks:
            if task.id in good_ids:
                review_state = "Buena"
            elif task.id in bad_ids:
                review_state = "Observada"
            elif task.id in review_pending_ids:
                review_state = "Pendiente de revision"
            elif task.status != Task.COMPLETED:
                review_state = "Aun no completada"
            else:
                review_state = "Sin clasificar"

            review_lines.append(
                f"[{review_state}] {task.name} | Estado: {_task_status_label(task.status)} | "
                f"Prioridad: {task.priority} | Responsable: {_user_name(task.in_charge)}"
            )

        history_entries = list(
            ReviewTaskHistory.objects.filter(review_task__project_id=project_id)
            .prefetch_related("good_tasks", "bad_tasks")
            .order_by("-created_at")
        )
        history_lines = []
        for history in history_entries:
            good_tasks = list(history.good_tasks.all())
            bad_tasks = list(history.bad_tasks.all())
            line = (
                f"{_format_datetime(history.created_at)} | {history.name} | "
                f"Buenas: {len(good_tasks)} | Observadas: {len(bad_tasks)}"
            )
            if good_tasks:
                line += f" | Ejemplo buena: {good_tasks[0].name}"
            if bad_tasks:
                line += f" | Ejemplo observada: {bad_tasks[0].name}"
            history_lines.append(line)

        if not history_lines:
            history_lines = ["No hay historial de revisiones guardado."]

        files = list(
            File.objects.filter(evidence__task__project_id=project_id)
            .select_related("evidence__task", "user")
            .order_by("-uploaded_at")
        )
        extension_counter = Counter(
            (os.path.splitext(file.file.name)[1].lower() or ".sin_ext")
            for file in files
        )
        files_by_task = Counter(
            file.evidence.task.name
            for file in files
            if getattr(file, "evidence", None) and getattr(file.evidence, "task", None)
        )

        evidence_lines = [
            f"Total de archivos de evidencia: {len(files)}",
            f"Tareas con archivos adjuntos: {len(files_by_task)}",
        ]

        if extension_counter:
            ext_summary = ", ".join(
                f"{extension}: {count}"
                for extension, count in extension_counter.most_common(6)
            )
            evidence_lines.append(f"Tipos de archivo mas usados: {ext_summary}")
        else:
            evidence_lines.append("No hay archivos cargados en evidencias.")

        if files_by_task:
            most_documented = ", ".join(
                f"{task_name} ({count})"
                for task_name, count in files_by_task.most_common(5)
            )
            evidence_lines.append(f"Tareas con mas evidencia: {most_documented}")

        for file in files[:12]:
            uploaded_by = _user_name(file.user)
            task_name = file.evidence.task.name if file.evidence and file.evidence.task else "Sin tarea"
            extension = os.path.splitext(file.file.name)[1].lower() or ".sin_ext"
            evidence_lines.append(
                f"{_format_datetime(file.uploaded_at)} | {task_name} | {extension} | Subido por: {uploaded_by}"
            )

        changes = list(
            TaskChange.objects.filter(task__project_id=project_id)
            .select_related("task")
            .order_by("-timestamp")[:120]
        )
        timeline_lines = [
            f"{_format_datetime(change.timestamp)} | {_change_type_label(change.change_type)} | {change.task.name}"
            for change in changes
        ]
        if not timeline_lines:
            timeline_lines = ["No hay cambios registrados en tareas."]

        payload = {
            "project_name": project.name,
            "project_code": project.code or "Sin codigo",
            "generated_at": timezone.localtime(timezone.now()).strftime("%Y-%m-%d %H:%M"),
            "approval_status": "Aprobable" if is_approvable else "Pendiente",
            "summary_cards": [
                {"label": "Tareas", "value": total_tasks, "color": "#0B3C5D"},
                {"label": "Completadas", "value": completed_count, "color": "#15803D"},
                {"label": "Buenas", "value": len(good_ids), "color": "#166534"},
                {"label": "Observadas", "value": len(bad_ids), "color": "#B45309"},
            ],
            "project_meta": project_meta_lines,
            "kpi_lines": kpi_lines,
            "review_lines": review_lines,
            "history_lines": history_lines,
            "evidence_lines": evidence_lines,
            "timeline_lines": timeline_lines,
            "footer_note": "Documento generado automaticamente por TestTask",
        }

        pdf_bytes = build_project_review_pdf(payload)
        filename_base = slugify(project.name) or f"project-{project.id}"
        filename = f"informe-evaluacion-{filename_base}-{timezone.now().strftime('%Y%m%d')}.pdf"

        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Content-Length"] = str(len(pdf_bytes))
        return response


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
