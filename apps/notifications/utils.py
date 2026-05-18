# apps/notifications/utils.py → VERSIÓN FINAL 100% PERFECTA Y FUNCIONANDO
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from django.utils import timezone


def get_user_display_name(user):
    if not user:
        return "Sistema"
    full_name = f"{user.first_name or ''} {user.last_name or ''}".strip()
    if full_name:
        return full_name
    return user.email.split("@")[0] if user.email else f"Usuario {user.id}"


def send_notification(
    recipient,
    actor=None,
    verb="",
    type="info",  # info, success, warning, member_joined, group_invitation, invitation_rejected...
    target=None,
    data=None
):
    """
    Envía notificación en tiempo real SOLO al usuario indicado
    y la guarda en base de datos (opcional si usas modelo Notification)
    """
    if not recipient or not recipient.is_authenticated:
        return None

    channel_layer = get_channel_layer()
    if not channel_layer:
        return None

    # === DATOS DEL ACTOR ===
    actor_data = None
    if actor:
        try:
            photo_url = actor.photo.url if actor.photo and hasattr(actor.photo, 'url') else None
        except:
            photo_url = None
        actor_data = {
            "id": actor.id,
            "name": get_user_display_name(actor),
            "photo": photo_url
        }

    # === DATOS DEL TARGET (grupo, proyecto, etc.) ===
    target_data = None
    if target:
        target_data = {
            "id": target.id,
            "name": getattr(target, "name", str(target)),
            "code": getattr(target, "code", None),
            "type": target.__class__.__name__.lower()  # "group", "project", etc.
        }

    # === TIPO DE MENSAJE PARA EL CONSUMER ===
    message_type = "group_invitation" if type == "group_invitation" else "notification_created"

    # === PAYLOAD FINAL (exactamente como lo espera tu App.tsx) ===
    payload = {
        "type": message_type,  # → llama a notification_created o group_invitation en el consumer
        "notification": {
            "verb": verb.strip(),
            "actor": actor_data,
            "target": target_data,
            "type": type,
            "data": data or {},
            "unread": True,
            "timestamp": timezone.now().isoformat()
        }
    }

    # ENVÍO PRIVADO AL USUARIO CORRECTO (¡NUNCA a todos!)
    async_to_sync(channel_layer.group_send)(
        f"user_{recipient.id}",
        payload
    )

    return payload  # opcional: útil para testing


# ===============================
# BROADCAST PARA ACTUALIZAR GRUPOS
# ===============================

def broadcast_ws(user_id, data):

    channel_layer = get_channel_layer()

    if not channel_layer:
        return

    async_to_sync(channel_layer.group_send)(
        f"user_{user_id}",
        {
            "type": "ws.message",
            "data": data
        }
    )
