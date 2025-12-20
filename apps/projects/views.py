from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Q
from rest_framework.permissions import IsAuthenticated
from apps.projects.models import Project, ProjectInvitation, ArchivedProject
from apps.task.models import Task
from .serializers import ArchivedProjectSerializer, ProjectSerializer
from apps.projects.utils import archive_project, notify_assigned_users, notify_invitation_users
from apps.projects.utils import restore_project
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
class ProjectViewSet(viewsets.ModelViewSet):
    queryset = Project.objects.all()
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]


    def get_queryset(self):
        user = self.request.user
        search = self.request.query_params.get("search") 
        qs = Project.objects.filter(Q(in_charge=user) | Q(assign=user)).distinct()

        if search:
            qs = qs.filter(name__icontains=search.strip())  

        return qs.order_by("-id") 

    def perform_create(self, serializer):
        project = serializer.save()
        notify_assigned_users(project)

    def perform_update(self, serializer):
        project = serializer.save()
        notify_assigned_users(project)

    def perform_destroy(self, instance):
        project_id = instance.id
        instance.delete()
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f"project_{project_id}",
            {
                "type": "send_project_reload",
                "data": {
                    "type": "project_reload", 
                    "action": "deleted",
                    "project_id": project_id
                }
            }
        )


    @action(detail=True, methods=['post'])
    def archive(self, request, pk=None):
        project = self.get_object()
        try:
            archived_project = archive_project(project)
            return Response({"detail": "Proyecto archivado correctamente."}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"detail": f"Error archivando proyecto: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)



    @action(detail=False, methods=['post'], url_path='invite-by-code')
    def invite_by_code(self, request):
        user = request.user
        code = request.data.get('code', '').strip()

        if not code:
            return Response({"detail": "El código es requerido."}, status=status.HTTP_400_BAD_REQUEST)

        # ⚠️ Si ya existe un proyecto con ese código
        if Project.objects.filter(code=code).exists():
            project = Project.objects.get(code=code)
            notify_assigned_users(project)
            return Response({
                "detail": "El proyecto ya fue creado, usa join-by-code.",
                "project_id": project.id
            }, status=status.HTTP_400_BAD_REQUEST)

        # 🔔 Crear o buscar invitación
        invitation, created = ProjectInvitation.objects.get_or_create(code=code, user=user)

        # Usuarios invitados hasta ahora
        invited_users = ProjectInvitation.objects.filter(code=code).select_related("user")
        users_data = [
            {
                "id": inv.user.id,
                "first_name": inv.user.first_name,
                "last_name": inv.user.last_name,
            }
            for inv in invited_users
        ]

        # Notificación por WebSocket
        notify_invitation_users(
            invite_code=code,
            project_id=None,
            user={
                "id": user.id,
                "first_name": user.first_name,
                "last_name": user.last_name,
            }
        )

        return Response({
            "detail": "Invitación registrada correctamente." if created else "Ya estabas invitado con ese código.",
            "users": users_data,
        }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)



    @action(detail=False, methods=['post'], url_path='join-by-code')
    def join_by_code(self, request):
        user = request.user
        code = request.data.get('code', '').strip()

        if not code:
            return Response({"detail": "El código es requerido."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            project = Project.objects.get(code=code)
        except Project.DoesNotExist:
            return Response({"detail": "Proyecto con ese código no encontrado."}, status=status.HTTP_404_NOT_FOUND)

        if user not in project.assign.all():
            project.assign.add(user)
            project.save()

        serializer = self.get_serializer(project)
        notify_assigned_users(project)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'], url_path='invitations')
    def get_invitations(self, request):
            code = request.query_params.get('code', '').strip()

            if not code:
                return Response({"detail": "El código es requerido."}, status=status.HTTP_400_BAD_REQUEST)

            invited_users = ProjectInvitation.objects.filter(code=code).select_related("user")

            if not invited_users.exists():
                return Response({"detail": "No hay usuarios invitados para este código."}, status=status.HTTP_404_NOT_FOUND)

            users_data = [
                {
                    "id": inv.user.id,
                    "first_name": inv.user.first_name,
                    "last_name": inv.user.last_name,
                }
                for inv in invited_users
            ]

            return Response({"users": users_data}, status=status.HTTP_200_OK)
            
    @action(detail=False, methods=['get'], url_path='dashboard-stats-projects')
   
    def dashboard_stats_projects(self, request):
        user = request.user
        print("USUARIO:", user)

        # 1. Proyectos activos
        active_projects = Project.objects.filter(
            Q(in_charge=user) | Q(assign=user),
            active=True
        ).distinct().count()

        # 2. Tareas por estado
        user_projects = Project.objects.filter(
            Q(in_charge=user) | Q(assign=user)
        ).values_list('id', flat=True)

        tasks = Task.objects.filter(project_id__in=user_projects)
        completed = tasks.filter(status='Completed').count()
        in_progress = tasks.filter(status='In_Progress').count()
        pending = tasks.filter(status='Created').count()
        total_tasks = completed + in_progress + pending

        # 3. Progreso global
        progress = round((completed / total_tasks * 100), 1) if total_tasks > 0 else 0

        # 4. Tareas por día (últimos 7 días)
        from django.utils import timezone
        from datetime import timedelta

        today = timezone.now().date()
        week_data = []
        days = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]

        for i in range(6, -1, -1):  # Hoy → 7 días atrás
            day = today - timedelta(days=i)
            count = tasks.filter(date_created__date=day).count()  # CAMBIADO AQUÍ
            week_data.append({
                "name": days[day.weekday()],
                "tareas": count
            })

        return Response({
            "active_projects": active_projects,
            "completed_tasks": completed,
            "in_progress_tasks": in_progress,
            "pending_tasks": pending,
            "global_progress": f"{progress}%",
            "week_tasks": week_data,
            "pie_data": [
                {"name": "Completadas", "value": completed},
                {"name": "En Progreso", "value": in_progress},
                {"name": "Pendientes", "value": pending},
            ]
        })


class ArchivedProjectViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ArchivedProject.objects.all()
    serializer_class = ArchivedProjectSerializer
    # permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return ArchivedProject.objects.filter(Q(in_charge=user) | Q(assign=user)).distinct()

    @action(detail=True, methods=['post'])
    def restore(self, request, pk=None):
        archived_project = self.get_object()
        new_code = request.data.get('new_code')  

        try:
            project = restore_project(archived_project, new_code)
            return Response({
                "detail": "Proyecto restaurado correctamente.",
                "project_id": project.id,
                "code": project.code,
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"detail": f"Error restaurando proyecto: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)
