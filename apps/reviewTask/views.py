# views.py
import os
from collections import Counter
from zoneinfo import ZoneInfo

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
from apps.reviewTask.models import ReviewTask, ReviewTaskHistory, TaskReviewDecision
from django.db import transaction
from rest_framework.permissions import IsAuthenticated
from apps.notifications.utils import send_notification
from apps.task.models import Task, TaskChange

from .pdf_report import build_project_review_pdf
from .serializers import (
    ReviewTaskHistorySerializer,
    TaskWithFilesSerializer,
    ReviewTaskUpdateSerializer,
)

COSTA_RICA_TIME_ZONE = ZoneInfo("America/Costa_Rica")


def _format_datetime(value) -> str:
    if value is None:
        return "No definido"
    return timezone.localtime(value, COSTA_RICA_TIME_ZONE).strftime("%Y-%m-%d %H:%M")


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
    permission_classes = [IsAuthenticated]
    def get(self, request, project_id):
        from apps.projects.access import accessible_projects
        get_object_or_404(accessible_projects(request.user), pk=project_id)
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

        decisions = {
            decision.task_id: {
                'status': decision.status,
                'reason': decision.reason,
                'reviewer': _user_name(decision.reviewer) if decision.reviewer else None,
                'reviewed_at': decision.reviewed_at,
            }
            for decision in TaskReviewDecision.objects.filter(task__project_id=project_id).select_related('reviewer')
        }

        return Response(
            {
                "tasks": tasks_serialized,
                "good_task_ids": good_task_ids,
                "bad_task_ids": bad_task_ids,
                "decisions": decisions,
            },
            status=status.HTTP_200_OK,
        )



class ProjectFilesView(APIView):
    def get(self, request, project_id):
        from apps.projects.access import accessible_projects
        get_object_or_404(accessible_projects(request.user), pk=project_id)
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
            "generated_at": timezone.localtime(
                timezone.now(), COSTA_RICA_TIME_ZONE
            ).strftime("%Y-%m-%d %H:%M"),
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
        report_date = timezone.localtime(
            timezone.now(), COSTA_RICA_TIME_ZONE
        ).strftime("%Y%m%d")
        filename = f"informe-evaluacion-{filename_base}-{report_date}.pdf"

        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Content-Length"] = str(len(pdf_bytes))
        return response


class SaveReviewTasks(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        serializer = ReviewTaskUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        project_id = serializer.validated_data["project_id"]
        project = get_object_or_404(Project, pk=project_id)
        if project.in_charge_id != request.user.pk:
            return Response({'detail': 'Solo el responsable del proyecto puede revisar tareas.'}, status=status.HTTP_403_FORBIDDEN)
        good_task_ids = serializer.validated_data.get("good_task_ids", [])
        bad_task_ids = serializer.validated_data.get("bad_task_ids", [])
        reasons = serializer.validated_data.get('reasons', {})

        valid_ids = set(Task.objects.filter(project_id=project_id, active=True).values_list('id', flat=True))
        selected_ids = set(good_task_ids) | set(bad_task_ids)
        if not selected_ids <= valid_ids:
            return Response({'detail': 'La revisión contiene tareas ajenas o inactivas.'}, status=status.HTTP_400_BAD_REQUEST)
        if Task.objects.filter(pk__in=selected_ids).exclude(status=Task.COMPLETED).exists():
            return Response({'detail': 'Solo se pueden evaluar tareas completadas.'}, status=status.HTTP_400_BAD_REQUEST)
        for task_id in bad_task_ids:
            existing = TaskReviewDecision.objects.filter(task_id=task_id).first()
            legacy_rejection = existing and existing.status == TaskReviewDecision.CHANGES_REQUESTED
            if not legacy_rejection and not (reasons.get(str(task_id), '') or (existing.reason if existing else '')).strip():
                return Response({'detail': f'Explica los cambios solicitados para la tarea {task_id}.'}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            review_task, _ = ReviewTask.objects.get_or_create(project_id=project_id)
            review_task.good_tasks.set(good_task_ids)
            review_task.bad_tasks.set(bad_task_ids)
            for task_id in valid_ids:
                desired = (TaskReviewDecision.APPROVED if task_id in good_task_ids else
                           TaskReviewDecision.CHANGES_REQUESTED if task_id in bad_task_ids else TaskReviewDecision.IN_REVIEW)
                decision, _ = TaskReviewDecision.objects.get_or_create(task_id=task_id)
                if decision.status != desired or (str(task_id) in reasons and decision.reason != reasons[str(task_id)]):
                    old_status = decision.status
                    decision.status = desired
                    decision.reason = (reasons.get(str(task_id), decision.reason) if desired == TaskReviewDecision.CHANGES_REQUESTED else '')
                    decision.reviewer = request.user if desired != TaskReviewDecision.IN_REVIEW else None
                    decision.reviewed_at = timezone.now() if desired != TaskReviewDecision.IN_REVIEW else None
                    decision.save(update_fields=['status', 'reason', 'reviewer', 'reviewed_at'])
                    if old_status != desired and desired != TaskReviewDecision.IN_REVIEW:
                        task = Task.objects.get(pk=task_id)
                        members = set(project.assign.values_list('id', flat=True)) | {project.in_charge_id}
                        recipients = task.assign.filter(pk__in=members).exclude(pk=request.user.pk)
                        for recipient in recipients:
                            send_notification(recipient, request.user,
                                              f'La tarea "{task.name}" fue aprobada' if desired == TaskReviewDecision.APPROVED else f'La tarea "{task.name}" requiere cambios',
                                              'task_approved' if desired == TaskReviewDecision.APPROVED else 'task_changes_requested',
                                              task, {'url': f'/projects/{project_id}', 'project_id': project_id,
                                                     'task_id': task_id, 'message': decision.reason})

        return Response({"message": "Tareas guardadas correctamente"}, status=status.HTTP_200_OK)


class ResubmitTaskReviewView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, task_id):
        task = get_object_or_404(Task.objects.select_related('project'), pk=task_id, active=True, project__active=True)
        if not task.assign.filter(pk=request.user.pk).exists() or not task.project.assign.filter(pk=request.user.pk).exists():
            return Response({'detail': 'No estás asignado a esta tarea del proyecto.'}, status=status.HTTP_403_FORBIDDEN)
        if task.status != Task.COMPLETED:
            return Response({'detail': 'Completa la tarea antes de enviarla a revisión.'}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            decision = TaskReviewDecision.objects.select_for_update().filter(task=task).first()
            if not decision or decision.status != TaskReviewDecision.CHANGES_REQUESTED:
                return Response({'detail': 'Esta tarea no tiene cambios pendientes.'}, status=status.HTTP_400_BAD_REQUEST)
            decision.status = TaskReviewDecision.IN_REVIEW
            decision.reviewer = None
            decision.reviewed_at = None
            decision.save(update_fields=['status', 'reviewer', 'reviewed_at'])
            review = ReviewTask.objects.filter(project=task.project).first()
            if review:
                review.bad_tasks.remove(task)
            if task.project.in_charge_id != request.user.pk:
                send_notification(task.project.in_charge, request.user,
                                  f'La tarea "{task.name}" volvió a revisión', 'task_resubmitted', task,
                                  {'url': f'/projects/{task.project_id}', 'project_id': task.project_id, 'task_id': task.pk})
        return Response({'status': TaskReviewDecision.IN_REVIEW})


class ReviewTaskHistoryViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = ReviewTaskHistorySerializer
    queryset = ReviewTaskHistory.objects.all()
    lookup_field = "pk"

    def get_queryset(self):
        project_id = self.kwargs.get("project_id")
        from apps.projects.access import accessible_projects
        if not accessible_projects(self.request.user).filter(pk=project_id).exists():
            return ReviewTaskHistory.objects.none()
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
        from apps.projects.access import accessible_projects
        project = get_object_or_404(accessible_projects(request.user), pk=project_id)
        if project.in_charge_id != request.user.pk:
            return Response({'detail': 'Solo el responsable puede guardar revisiones.'}, status=status.HTTP_403_FORBIDDEN)

        name = request.data.get("name")
        good_task_ids = request.data.get("good_task_ids", [])
        bad_task_ids = request.data.get("bad_task_ids", [])

        if not name:
            return Response({"detail": "El nombre es obligatorio"}, status=status.HTTP_400_BAD_REQUEST)

        review_task, _ = ReviewTask.objects.get_or_create(project_id=project_id)

        # Crear el historial y asignar tareas buenas y malas
        history = ReviewTaskHistory.objects.create(review_task=review_task, name=name)
        history.good_tasks.set(Task.objects.filter(project_id=project_id, id__in=good_task_ids))
        history.bad_tasks.set(Task.objects.filter(project_id=project_id, id__in=bad_task_ids))

        serializer = self.get_serializer(history)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        pk = kwargs.get("pk")
        try:
            history = self.get_object()
        except ReviewTaskHistory.DoesNotExist:
            return Response({"detail": "Historial no encontrado"}, status=status.HTTP_404_NOT_FOUND)

        if history.review_task.project.in_charge_id != request.user.pk:
            return Response({'detail': 'Solo el responsable puede modificar revisiones.'}, status=status.HTTP_403_FORBIDDEN)

        name = request.data.get("name", history.name)
        good_task_ids = request.data.get("good_task_ids", [])
        bad_task_ids = request.data.get("bad_task_ids", [])

        history.name = name
        history.good_tasks.set(Task.objects.filter(project_id=self.kwargs['project_id'], id__in=good_task_ids))
        history.bad_tasks.set(Task.objects.filter(project_id=self.kwargs['project_id'], id__in=bad_task_ids))
        history.save()

        serializer = self.get_serializer(history)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        pk = kwargs.get("pk")
        try:
            history = self.get_object()
        except ReviewTaskHistory.DoesNotExist:
            return Response({"detail": "Historial no encontrado"}, status=status.HTTP_404_NOT_FOUND)

        if history.review_task.project.in_charge_id != request.user.pk:
            return Response({'detail': 'Solo el responsable puede eliminar revisiones.'}, status=status.HTTP_403_FORBIDDEN)

        history.delete()
        return Response({"message": "Historial eliminado"}, status=status.HTTP_204_NO_CONTENT)





@api_view(['GET'])
def tasks_status_summary(request, project_id):
    from apps.projects.access import accessible_projects
    get_object_or_404(accessible_projects(request.user), pk=project_id)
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
    from apps.projects.access import accessible_projects
    get_object_or_404(accessible_projects(request.user), pk=project_id)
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
    from apps.projects.access import accessible_projects
    get_object_or_404(accessible_projects(request.user), pk=project_id)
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
