# from rest_framework import viewsets, status
# from rest_framework.decorators import action
# from rest_framework.response import Response
# from django.db.models import Q
# from rest_framework.permissions import IsAuthenticated
# from apps.projects.models import Project, ProjectInvitation, ArchivedProject
# from apps.task.models import Task
# from .serializers import ArchivedProjectSerializer, ProjectSerializer
# from apps.projects.utils import archive_project, notify_assigned_users, notify_invitation_users
# from apps.projects.utils import restore_project
# from asgiref.sync import async_to_sync
# from channels.layers import get_channel_layer
# class ProjectViewSet(viewsets.ModelViewSet):
#     queryset = Project.objects.all()
#     serializer_class = ProjectSerializer
#     permission_classes = [IsAuthenticated]


#     def get_queryset(self):
#         user = self.request.user
#         search = self.request.query_params.get("search") 
#         qs = Project.objects.filter(Q(in_charge=user) | Q(assign=user)).distinct()

#         if search:
#             qs = qs.filter(name__icontains=search.strip())  

#         return qs.order_by("-id") 

#     def perform_create(self, serializer):
#         project = serializer.save()
#         notify_assigned_users(project)

#     def perform_update(self, serializer):
#         project = serializer.save()
#         notify_assigned_users(project)

#     def perform_destroy(self, instance):
#         project_id = instance.id
#         instance.delete()
#         channel_layer = get_channel_layer()
#         async_to_sync(channel_layer.group_send)(
#             f"project_{project_id}",
#             {
#                 "type": "send_project_reload",
#                 "data": {
#                     "type": "project_reload", 
#                     "action": "deleted",
#                     "project_id": project_id
#                 }
#             }
#         )


#     @action(detail=True, methods=['post'])
#     def archive(self, request, pk=None):
#         project = self.get_object()
#         try:
#             archived_project = archive_project(project)
#             return Response({"detail": "Proyecto archivado correctamente."}, status=status.HTTP_200_OK)
#         except Exception as e:
#             return Response({"detail": f"Error archivando proyecto: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)



#     @action(detail=False, methods=['post'], url_path='invite-by-code')
#     def invite_by_code(self, request):
#         user = request.user
#         code = request.data.get('code', '').strip()

#         if not code:
#             return Response({"detail": "El código es requerido."}, status=status.HTTP_400_BAD_REQUEST)

#         # ⚠️ Si ya existe un proyecto con ese código
#         if Project.objects.filter(code=code).exists():
#             project = Project.objects.get(code=code)
#             notify_assigned_users(project)
#             return Response({
#                 "detail": "El proyecto ya fue creado, usa join-by-code.",
#                 "project_id": project.id
#             }, status=status.HTTP_400_BAD_REQUEST)

#         # 🔔 Crear o buscar invitación
#         invitation, created = ProjectInvitation.objects.get_or_create(code=code, user=user)

#         # Usuarios invitados hasta ahora
#         invited_users = ProjectInvitation.objects.filter(code=code).select_related("user")
#         users_data = [
#             {
#                 "id": inv.user.id,
#                 "first_name": inv.user.first_name,
#                 "last_name": inv.user.last_name,
#             }
#             for inv in invited_users
#         ]

#         # Notificación por WebSocket
#         notify_invitation_users(
#             invite_code=code,
#             project_id=None,
#             user={
#                 "id": user.id,
#                 "first_name": user.first_name,
#                 "last_name": user.last_name,
#             }
#         )

#         return Response({
#             "detail": "Invitación registrada correctamente." if created else "Ya estabas invitado con ese código.",
#             "users": users_data,
#         }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)



#     @action(detail=False, methods=['post'], url_path='join-by-code')
#     def join_by_code(self, request):
#         user = request.user
#         code = request.data.get('code', '').strip()

#         if not code:
#             return Response({"detail": "El código es requerido."}, status=status.HTTP_400_BAD_REQUEST)

#         try:
#             project = Project.objects.get(code=code)
#         except Project.DoesNotExist:
#             return Response({"detail": "Proyecto con ese código no encontrado."}, status=status.HTTP_404_NOT_FOUND)

#         if user not in project.assign.all():
#             project.assign.add(user)
#             project.save()

#         serializer = self.get_serializer(project)
#         notify_assigned_users(project)
#         return Response(serializer.data, status=status.HTTP_200_OK)

#     @action(detail=False, methods=['get'], url_path='invitations')
#     def get_invitations(self, request):
#             code = request.query_params.get('code', '').strip()

#             if not code:
#                 return Response({"detail": "El código es requerido."}, status=status.HTTP_400_BAD_REQUEST)

#             invited_users = ProjectInvitation.objects.filter(code=code).select_related("user")

#             if not invited_users.exists():
#                 return Response({"detail": "No hay usuarios invitados para este código."}, status=status.HTTP_404_NOT_FOUND)

#             users_data = [
#                 {
#                     "id": inv.user.id,
#                     "first_name": inv.user.first_name,
#                     "last_name": inv.user.last_name,
#                 }
#                 for inv in invited_users
#             ]

#             return Response({"users": users_data}, status=status.HTTP_200_OK)
            
#     @action(detail=False, methods=['get'], url_path='dashboard-stats-projects')
   
#     def dashboard_stats_projects(self, request):
#         user = request.user
#         print("USUARIO:", user)

#         # 1. Proyectos activos
#         active_projects = Project.objects.filter(
#             Q(in_charge=user) | Q(assign=user),
#             active=True
#         ).distinct().count()

#         # 2. Tareas por estado
#         user_projects = Project.objects.filter(
#             Q(in_charge=user) | Q(assign=user)
#         ).values_list('id', flat=True)

#         tasks = Task.objects.filter(project_id__in=user_projects)
#         completed = tasks.filter(status='Completed').count()
#         in_progress = tasks.filter(status='In_Progress').count()
#         pending = tasks.filter(status='Created').count()
#         total_tasks = completed + in_progress + pending

#         # 3. Progreso global
#         progress = round((completed / total_tasks * 100), 1) if total_tasks > 0 else 0

#         # 4. Tareas por día (últimos 7 días)
#         from django.utils import timezone
#         from datetime import timedelta

#         today = timezone.now().date()
#         week_data = []
#         days = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]

#         for i in range(6, -1, -1):  # Hoy → 7 días atrás
#             day = today - timedelta(days=i)
#             count = tasks.filter(date_created__date=day).count()  # CAMBIADO AQUÍ
#             week_data.append({
#                 "name": days[day.weekday()],
#                 "tareas": count
#             })

#         return Response({
#             "active_projects": active_projects,
#             "completed_tasks": completed,
#             "in_progress_tasks": in_progress,
#             "pending_tasks": pending,
#             "global_progress": f"{progress}%",
#             "week_tasks": week_data,
#             "pie_data": [
#                 {"name": "Completadas", "value": completed},
#                 {"name": "En Progreso", "value": in_progress},
#                 {"name": "Pendientes", "value": pending},
#             ]
#         })


# class ArchivedProjectViewSet(viewsets.ReadOnlyModelViewSet):
#     queryset = ArchivedProject.objects.all()
#     serializer_class = ArchivedProjectSerializer
#     # permission_classes = [IsAuthenticated]

#     def get_queryset(self):
#         user = self.request.user
#         return ArchivedProject.objects.filter(Q(in_charge=user) | Q(assign=user)).distinct()

#     @action(detail=True, methods=['post'])
#     def restore(self, request, pk=None):
#         archived_project = self.get_object()
#         new_code = request.data.get('new_code')  

#         try:
#             project = restore_project(archived_project, new_code)
#             return Response({
#                 "detail": "Proyecto restaurado correctamente.",
#                 "project_id": project.id,
#                 "code": project.code,
#             }, status=status.HTTP_200_OK)
#         except Exception as e:
#             return Response({"detail": f"Error restaurando proyecto: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)




from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.permissions import BasePermission, IsAuthenticated
from django.shortcuts import get_object_or_404
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from apps.projects.models import Project, ProjectInvitation, ArchivedProject
from apps.groups.models import Group
from apps.task.models import Task
from apps.files.models import File
from .serializers import ProjectSerializer, ArchivedProjectSerializer
from apps.projects.utils import archive_project, notify_assigned_users, notify_invitation_users, restore_project
from apps.projects.exceptions import (
    ProjectArchiveError,
    ProjectCodeConflictError,
    ProjectRestoreError,
)


class IsProjectInCharge(BasePermission):
    """Permiso: solo el in_charge puede realizar acciones de escritura sensibles"""
    def has_object_permission(self, request, view, obj):
        return obj.in_charge == request.user


class ProjectViewSet(viewsets.ModelViewSet):
    queryset = Project.objects.all()
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        """
        Permisos dinámicos:
        - Lectura: cualquier autenticado que esté asignado o in_charge
        - Escritura sensible: solo in_charge
        """
        if self.action in ['list', 'retrieve', 'join_by_code', 'invite_by_code', 'get_invitations']:
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsProjectInCharge()]

    def get_queryset(self):
        user = self.request.user
        search = self.request.query_params.get("search", "").strip()
        
        qs = Project.objects.filter(
            Q(in_charge=user) | Q(assign=user)
        ).distinct().select_related('in_charge').prefetch_related('assign')
        
        if search:
            qs = qs.filter(name__icontains=search)

        now = timezone.now()
        # Una tarea está vencida cuando su fecha de fin ya pasó y no está completada.
        qs = qs.annotate(
            overdue_tasks=Count(
                'tasks',
                filter=Q(tasks__end_date__lt=now) & ~Q(tasks__status=Task.COMPLETED),
                distinct=True,
            )
        )

        due = self.request.query_params.get("due", "").strip()
        if due == 'overdue':
            qs = qs.filter(overdue_tasks__gt=0)
        elif due == 'upcoming':
            qs = qs.filter(overdue_tasks=0)
            
        return qs.order_by("-id")

    def perform_create(self, serializer):
        project = serializer.save(in_charge=self.request.user)
        from apps.notifications.events import notify_project_assignments
        notify_project_assignments(project, self.request.user)
        notify_assigned_users(project)
        self._notify_project_update(project, "created")

    def perform_update(self, serializer):
        project_before = serializer.instance
        previous_ids = set(project_before.assign.values_list('id', flat=True))
        if project_before.in_charge_id:
            previous_ids.add(project_before.in_charge_id)
        project = serializer.save()
        from apps.notifications.events import notify_project_assignments
        notify_project_assignments(project, self.request.user, previous_ids)
        notify_assigned_users(project)
        self._notify_project_update(project, "updated")

    def perform_destroy(self, instance):
        project_id = instance.id
        instance.delete()
        self._notify_project_update_via_id(project_id, "deleted")

    def _notify_project_update(self, project, action):
        """Helper para notificar vía WebSocket"""
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f"project_{project.id}",
                {
                    "type": "send_project_reload",
                    "data": {
                        "type": "project_reload",
                        "action": action,
                        "project_id": project.id
                    }
                }
            )


       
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

    def _notify_project_update_via_id(self, project_id, action):
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f"project_{project_id}",
                {
                    "type": "send_project_reload",
                    "data": {
                        "type": "project_reload",
                        "action": action,
                        "project_id": project_id
                    }
                }
            )

    # ────────────────────────────────────────────────
    # NUEVO ENDPOINT: Importar miembros de un grupo
    # ────────────────────────────────────────────────
    @action(detail=True, methods=['post'], url_path='import-group-members')
    def import_group_members(self, request, pk=None):
        project = self.get_object()

        group_id = request.data.get('group_id')
        if not group_id:
            return Response({"detail": "Se requiere 'group_id'."}, status=400)

        group = get_object_or_404(
            Group,
            id=group_id,
            members=request.user  # seguridad: solo grupos donde el usuario participa
        )

        current_assigned = set(project.assign.values_list('id', flat=True))
        new_members = group.members.exclude(id__in=current_assigned)

        if not new_members.exists():
            return Response(
                {"detail": "No hay nuevos miembros para agregar desde este grupo."},
                status=200
            )

        project.assign.add(*new_members)
        project.save(update_fields=['updated_at'])
        from apps.notifications.events import notify_project_assignments
        notify_project_assignments(project, request.user, current_assigned | {project.in_charge_id})

        # Notificar a los nuevos miembros (individual o general)
        notify_assigned_users(project)  # opción conservadora: notifica a todos

        # Notificar cambio vía WebSocket
        self._notify_project_update(project, "members_imported")

        serializer = self.get_serializer(project)
        return Response({
            "detail": f"Se agregaron {new_members.count()} nuevos miembros desde '{group.name}'.",
            "project": serializer.data
        }, status=200)

    # ────────────────────────────────────────────────
    # Acciones existentes (con mejoras menores)
    # ────────────────────────────────────────────────
  

    @action(detail=False, methods=['post'], url_path='invite-by-code')
    def invite_by_code(self, request):
        code = request.data.get('code', '').strip().upper()
        if not code:
            return Response({"detail": "Código requerido."}, status=400)

        # Si ya existe proyecto → sugerir join
        if Project.objects.filter(code=code).exists():
            project = Project.objects.get(code=code)
            return Response({
                "detail": "Proyecto ya existe. Usa join-by-code para unirte.",
                "project_id": project.id,
                "action": "join_instead"
            }, status=200)  # ← mejor 200 que 400

        invitation, created = ProjectInvitation.objects.get_or_create(
            code=code,
            user=request.user
        )

        invited_users = ProjectInvitation.objects.filter(code=code).select_related("user")
        users_data = [
            {"id": inv.user.id, "first_name": inv.user.first_name, "last_name": inv.user.last_name}
            for inv in invited_users
        ]

        notify_invitation_users(
            invite_code=code,
            project_id=None,
            user={
                "id": request.user.id,
                "first_name": request.user.first_name,
                "last_name": request.user.last_name,
            }
        )

        return Response({
            "detail": "Invitación registrada." if created else "Ya estabas invitado.",
            "users": users_data
        }, status=201 if created else 200)

    @action(detail=False, methods=['get'], url_path='invitations')
    def get_invitations(self, request):
        code = request.query_params.get('code', '').strip().upper()
        if not code:
            return Response({"detail": "El codigo es requerido."}, status=400)

        project = Project.objects.filter(code=code).only('id', 'in_charge_id').first()
        if project and project.in_charge_id != request.user.id and not project.assign.filter(pk=request.user.pk).exists():
            return Response({"detail": "No tienes acceso a las invitaciones de este proyecto."}, status=404)

        invitations = ProjectInvitation.objects.filter(code=code).select_related('user').order_by('invited_at')
        users = [
            {"id": invitation.user_id, "first_name": invitation.user.first_name, "last_name": invitation.user.last_name}
            for invitation in invitations
        ]
        return Response({"users": users}, status=200)

    @action(detail=False, methods=['post'], url_path='join-by-code')
    def join_by_code(self, request):
        code = request.data.get('code', '').strip().upper()
        if not code:
            return Response({"detail": "Código requerido."}, status=400)

        project = get_object_or_404(Project, code=code)

        if request.user in project.assign.all():
            return Response({"detail": "Ya estás asignado al proyecto."}, status=200)

        project.assign.add(request.user)
        project.save()

        if project.in_charge_id != request.user.id:
            from apps.notifications.utils import get_user_display_name, send_notification
            send_notification(project.in_charge, request.user,
                              f'{get_user_display_name(request.user)} se unió a tu proyecto "{project.name}"',
                              'project_member_joined', project,
                              {'url': f'/projects/{project.pk}', 'project_id': project.pk})

        notify_assigned_users(project)
        self._notify_project_update(project, "member_joined")

        serializer = self.get_serializer(project)
        return Response(serializer.data, status=200)

class ArchivedProjectViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ArchivedProject.objects.all()
    serializer_class = ArchivedProjectSerializer
    # permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        queryset = ArchivedProject.objects.filter(Q(in_charge=user) | Q(assign=user)).distinct()
        search = self.request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(description__icontains=search)
                | Q(code__icontains=search) | Q(in_charge__first_name__icontains=search)
                | Q(in_charge__last_name__icontains=search)
            )
        priority = self.request.query_params.get('priority', '')
        if priority in (Project.HIGH, Project.MEDIUM, Project.LOW):
            queryset = queryset.filter(priority=priority)
        return queryset.order_by('-archived_at', '-id')

    @staticmethod
    def _serialize_file_location(request, file_field):
        if not file_field:
            return {"relative_path": None, "url": None, "storage_path": None}

        data = {
            "relative_path": getattr(file_field, "name", None),
            "url": None,
            "storage_path": None,
        }

        try:
            file_url = file_field.url
            data["url"] = request.build_absolute_uri(file_url) if request else file_url
        except Exception:
            data["url"] = None

        try:
            data["storage_path"] = file_field.path
        except Exception:
            data["storage_path"] = None

        return data
    @action(detail=True, methods=['post'])
    def archive(self, request, pk=None):
            project = self.get_object()
            try:
                archive_project(project)
            except ProjectArchiveError as exc:
                return Response({"detail": str(exc)}, status=400)

            self._notify_project_update_via_id(project.id, "archived")
            return Response({"detail": "Proyecto archivado correctamente."}, status=200)
    
    @action(detail=True, methods=['post'])
    def restore(self, request, pk=None):
        archived_project = self.get_object()
        new_code = request.data.get('new_code')  

        try:
            project = restore_project(archived_project, new_code)
        except ProjectCodeConflictError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except ProjectRestoreError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        restored_project = Project.objects.prefetch_related('project_tags', 'assign').get(pk=project.pk)
        project_data = ProjectSerializer(restored_project, context={"request": request}).data
        project_photo_location = self._serialize_file_location(request, restored_project.photo)

        restored_files_qs = File.objects.filter(
            evidence__task__project_id=project.id
        ).select_related('evidence')
        restored_files_locations = [
            {
                "file_id": restored_file.id,
                "evidence_id": restored_file.evidence_id,
                **self._serialize_file_location(request, restored_file.file),
            }
            for restored_file in restored_files_qs
        ]

        return Response({
            "detail": "Proyecto restaurado correctamente.",
            "project_id": project.id,
            "code": project.code,
            "project": project_data,
            "project_photo_location": project_photo_location,
            "restored_files_locations": restored_files_locations,
        }, status=status.HTTP_200_OK)
