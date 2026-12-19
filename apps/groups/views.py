


# apps/groups/views.py → VERSIÓN FINAL 100% COMPLETA Y FUNCIONANDO (NADA FALTA)
from tokenize import group
from django.db import transaction
from django.db.models import Q
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from django.core.cache import cache
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action, api_view
from rest_framework.response import Response
from apps.projects.models import Project
from apps.user.models import UserAccount
from apps.notifications.utils import send_notification
from .models import Group, GroupInvitation
from .serializers import GroupSerializer, UserSimpleSerializer
from apps.notifications.utils import broadcast_ws

User = get_user_model()


# ==================== PERMISO ====================
class IsOwnerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.created_by == request.user


# ==================== DISPARADOR GLOBAL (TIEMPO REAL) ====================
def trigger_groups_update(group):

    if not group:
        return

    for member in group.members.all():

        broadcast_ws(
            member.id,
            {
                "type": "groups_updated",
                "group_id": group.id
            }
        )


# ==================== CHECK UPDATEUPDATE (PARA POLLING) ====================
@api_view(['GET'])
def check_groups_update(request):
    trigger = cache.get("groups_update_trigger")
    if trigger:
        cache.delete("groups_update_trigger")
        return Response({"updated": True, "trigger": trigger})
    return Response({"updated": False})


# ==================== VIEWSET ====================
class GroupViewSet(viewsets.ModelViewSet):
    queryset = Group.objects.all()
    serializer_class = GroupSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrReadOnly]

    def get_queryset(self):
            user = self.request.user
            search = self.request.query_params.get('search', '').strip()

            qs = Group.objects.filter(
                Q(members=user) | Q(created_by=user)
            ).distinct()

            if search:
                qs = qs.filter(name__icontains=search)

            return qs.select_related('created_by').prefetch_related('members').order_by('-created_at')
    def perform_create(self, serializer):
        group = serializer.save()
        trigger_groups_update(group)


    # EDICIÓN → AHORA SÍ EN TIEMPO REAL
    def partial_update(self, request, *args, **kwargs):
        group = self.get_object()
        if group.created_by != request.user:
            return Response({'error': 'Solo el creador puede editar'}, status=403)

        old_name = group.name
        response = super().partial_update(request, *args, **kwargs)  # ← Aquí YA se guardó

        # RECARGAMOS EL GRUPO PARA TENER EL NOMBRE NUEVO 100% SEGURO
        group.refresh_from_db()  # ← ESTA LÍNEA ES LA CLAVE QUE FALTABA

        if 'name' in request.data and request.data['name'] != old_name:
            actor_name = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.email.split("@")[0]
            for member in group.members.all():
                if member != request.user:
                    send_notification(
                        recipient=member,
                        actor=request.user,
                        verb=f"{actor_name} cambió el nombre del grupo a \"{group.name}\"",
                        type="group_renamed",
                        target=group
                    )

        trigger_groups_update(group)
        return response
        
    def destroy(self, request, *args, **kwargs):
        group = self.get_object()
        if group.created_by != request.user:
            return Response({'error': 'Solo el creador puede eliminar'}, status=403)

        group_name = group.name
        group_code = group.code
        members_to_notify = list(group.members.all())
        if group.created_by not in members_to_notify:
            members_to_notify.append(group.created_by)

        for member in members_to_notify:
            send_notification(
                recipient=member,
                actor=request.user,
                verb=f"El grupo \"{group_name}\" (código: {group_code}) ha sido eliminado",
                type="warning"
            )

        group_id = group.id
        members = list(group.members.all())

        group.delete()

        # enviar a todos los miembros
        for member in members:

            broadcast_ws(member.id, {
                "type": "groups_updated"
            })

        return Response({'message': f'Grupo "{group_name}" eliminado'}, status=200)

    # UNIRSE POR CÓDIGO
    @action(detail=False, methods=['post'])
    def join_by_code(self, request):
        code = request.data.get('code', '').strip().upper()
        if not code:
            return Response({'error': 'Código requerido'}, status=400)
        try:
            group = Group.objects.get(code=code)
        except Group.DoesNotExist:
            return Response({'error': 'Código inválido'}, status=404)

        if request.user in group.members.all():
            return Response({'message': 'Ya estás en este grupo'}, status=200)

        group.members.add(request.user)
        display_name = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.email.split("@")[0]

        if group.created_by != request.user:
            send_notification(
                recipient=group.created_by,
                actor=request.user,
                verb=f"{display_name} se unió a tu grupo \"{group.name}\"",
                type="member_joined",
                target=group
            )

        for member in group.members.exclude(id=request.user.id):
            if member != group.created_by:
                send_notification(
                    recipient=member,
                    actor=request.user,
                    verb=f"{display_name} se unió al grupo",
                    type="member_joined",
                    target=group
                )

        send_notification(
            recipient=request.user,
            verb=f"Te has unido al grupo \"{group.name}\"",
            type="success",
            target=group
        )

        trigger_groups_update(group)
        return Response({'message': '¡Te has unido al grupo!', 'group': GroupSerializer(group).data})

    # USUARIOS SUGERIDOS
    @action(detail=False, methods=['get'])
    def suggested_users(self, request):
        user_projects = Project.objects.filter(
            Q(assign=request.user) | Q(in_charge=request.user)
        ).values_list('id', flat=True)

        if not user_projects:
            return Response([])

        collaborators = UserAccount.objects.filter(
            Q(assigned_projects__id__in=user_projects) |
            Q(user__id__in=user_projects)
        ).exclude(id=request.user.id).distinct()[:20]

        serializer = UserSimpleSerializer(
            collaborators,
            many=True,
            context={'request': request}
        )

        return Response(serializer.data)


    # INVITAR MIEMBRO
    @action(detail=True, methods=['post'])
    def invite_member(self, request, pk=None):
        group = self.get_object()
        user_id = request.data.get('user_id')
        if not user_id:
            return Response({"error": "user_id requerido"}, status=400)

        try:
            invited_user = UserAccount.objects.get(id=user_id)
        except UserAccount.DoesNotExist:
            return Response({"error": "Usuario no encontrado"}, status=404)

        if invited_user == request.user:
            return Response({"error": "No puedes invitarte a ti mismo"}, status=400)
        if group.members.filter(id=invited_user.id).exists():
            return Response({"error": "Ya está en el grupo"}, status=400)

        now = timezone.now()
        with transaction.atomic():
            invitation, created = GroupInvitation.objects.select_for_update().get_or_create(
                group=group,
                invited_user=invited_user,
                defaults={
                    'expires_at': now + timedelta(days=1),
                    'accepted': None,
                },
            )
            if not created and invitation.accepted is None and invitation.expires_at > now:
                return Response({"message": "Invitación enviada correctamente"})

            if not created:
                invitation.expires_at = now + timedelta(days=1)
                invitation.accepted = None
                invitation.save(update_fields=['expires_at', 'accepted'])

            actor_name = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.email.split("@")[0]
            send_notification(
                recipient=invited_user,
                actor=request.user,
                verb=f"{actor_name} te invitó al grupo \"{group.name}\"",
                type="group_invitation",
                target=group,
                data={
                    "invitation_id": invitation.id,
                    "group_id": group.id,
                    "group_name": group.name,
                    "code": group.code
                },
                event_key=f'group-invitation:{invitation.pk}:{invitation.expires_at.isoformat()}',
            )

        return Response({"message": "Invitación enviada correctamente"})

    # ACEPTAR INVITACIÓN@action(detail=False, methods=['post'])
    @action(detail=False, methods=['post'])
    def accept_invitation(self, request):
        invitation_id = request.data.get('invitation_id')

        if not invitation_id:
            return Response({"error": "invitation_id requerido"}, status=400)

        try:
            invitation = GroupInvitation.objects.get(
                id=invitation_id,
                invited_user=request.user,
                accepted__isnull=True,
                expires_at__gt=timezone.now()
            )
        except GroupInvitation.DoesNotExist:
            return Response({"error": "Invitación no válida o expirada"}, status=404)

        # Añadimos al usuario al grupo
        invitation.group.members.add(request.user)
        invitation.accepted = True
        invitation.save()

        # RECARGAMOS EL GRUPO PARA TENER DATOS 100% ACTUALIZADOS
        invitation.group.refresh_from_db()

        # Nombre bonito del que se unió
        actor_name = f"{request.user.first_name} {request.user.last_name}".strip()
        if not actor_name:
            actor_name = request.user.email.split("@")[0]

        # NOTIFICAR A TODOS LOS MIEMBROS DEL GRUPO (excepto al que acaba de entrar)
        for member in invitation.group.members.all():
            if member != request.user:
                send_notification(
                    recipient=member,
                    actor=request.user,
                    verb=f"{actor_name} se unió al grupo",
                    type="member_joined",
                    target=invitation.group
                )

        # Disparamos el trigger global para que todos recarguen sus grupos
        trigger_groups_update(invitation.group)

        # Devolvemos el grupo completo para que el frontend del que aceptó lo tenga al instante
        return Response({
            "message": "Te has unido al grupo correctamente",
            "group": GroupSerializer(invitation.group).data
        })

    # RECHAZAR INVITACIÓN
    @action(detail=False, methods=['post'])
    def reject_invitation(self, request):
        invitation_id = request.data.get('invitation_id')
        if not invitation_id:
            return Response({"error": "invitation_id requerido"}, status=400)

        try:
            invitation = GroupInvitation.objects.get(
                id=invitation_id,
                invited_user=request.user,
                accepted__isnull=True,
                expires_at__gt=timezone.now()
            )
        except GroupInvitation.DoesNotExist:
            return Response({"error": "Invitación no válida o expirada"}, status=404)

        invitation.accepted = False
        invitation.save()

        rejecter_name = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.email.split("@")[0]

        send_notification(
            recipient=invitation.group.created_by,
            actor=request.user,
            verb=f"{rejecter_name} rechazó tu invitación al grupo \"{invitation.group.name}\"",
            type="invitation_rejected",
            target=invitation.group
        )

        return Response({"message": "Invitación rechazada"})

    @action(detail=True, methods=['post'])
    def remove_member(self, request, pk=None):

        group = self.get_object()

        if group.created_by != request.user:
            return Response(
                {'error': 'Solo el creador puede expulsar'},
                status=403
            )

        user_id = request.data.get('user_id')

        if not user_id:
            return Response(
                {'error': 'user_id requerido'},
                status=400
            )

        try:

            user_to_remove = User.objects.get(id=user_id)

        except User.DoesNotExist:

            return Response(
                {'error': 'Usuario no encontrado'},
                status=404
            )

        if user_to_remove not in group.members.all():

            return Response(
                {'error': 'El usuario no está en el grupo'},
                status=400
            )


        display_name = (
            f"{user_to_remove.first_name} {user_to_remove.last_name}".strip()
            or user_to_remove.email.split("@")[0]
        )


        group.members.remove(user_to_remove)


        send_notification(
            recipient=user_to_remove,
            actor=request.user,
            verb=f"Fuiste removido del grupo \"{group.name}\"",
            type="warning",
            target=group
        )


        for member in group.members.all():

            send_notification(
                recipient=member,
                actor=request.user,
                verb=f"{display_name} fue removido del grupo",
                type="member_removed",
                target=group
            )


        trigger_groups_update(group)


        return Response(
            {'message': 'Miembro removido'}
        )
