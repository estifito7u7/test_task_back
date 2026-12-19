from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
import logging

from .models import Notification

logger = logging.getLogger(__name__)


def get_user_display_name(user):
    if not user:
        return "Sistema"
    name = f"{user.first_name or ''} {user.last_name or ''}".strip()
    return name or (user.email.split('@')[0] if user.email else f"Usuario {user.id}")


def _publish_user_event(user_id, event):
    try:
        layer = get_channel_layer()
        if layer:
            async_to_sync(layer.group_send)(f"user_{user_id}", event)
    except Exception:
        # HTTP/domain writes remain authoritative. A reconnect reloads persisted
        # notifications when Redis is temporarily unavailable.
        logger.exception("No se pudo publicar un evento en tiempo real para el usuario %s", user_id)


def send_notification(
    recipient,
    actor=None,
    verb="",
    type="info",
    target=None,
    data=None,
    event_key=None,
):
    if (
        not recipient
        or not getattr(recipient, 'is_authenticated', False)
        or not getattr(recipient, 'is_active', False)
    ):
        return None

    values = {
        'actor': actor,
        'verb': verb.strip(),
        'type': type,
        'target': target,
        'data': data or {},
    }
    if event_key:
        notification, created = Notification.objects.get_or_create(
            recipient=recipient,
            event_key=event_key,
            defaults=values,
        )
    else:
        notification = Notification.objects.create(recipient=recipient, **values)
        created = True

    if not created:
        return notification

    from .serializers import NotificationSerializer
    payload = NotificationSerializer(notification).data

    def publish():
        _publish_user_event(
            recipient.pk,
            {
                "type": "group_invitation" if type == "group_invitation" else "notification_created",
                "notification": payload,
            },
        )

    transaction.on_commit(publish)
    return notification


def broadcast_notification_state(user_id, payload):
    """Publish an additive read-state event after its database commit."""
    transaction.on_commit(lambda: _publish_user_event(
        user_id,
        {'type': 'notification_state_changed', 'data': payload},
    ))


def broadcast_ws(user_id, data):
    transaction.on_commit(lambda: _publish_user_event(
        user_id,
        {"type": "ws.message", "data": data},
    ))
