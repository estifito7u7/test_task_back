# core/apps/notifications/serializers.py

from rest_framework import serializers
from .models import Notification
from apps.notifications.utils import get_user_display_name  # ¡Importa tu función!


class NotificationSerializer(serializers.ModelSerializer):
    actor = serializers.SerializerMethodField()
    target = serializers.SerializerMethodField()
    timestamp = serializers.DateTimeField(format="%Y-%m-%dT%H:%M:%S.%fZ", read_only=True)

    class Meta:
        model = Notification
        fields = ['id', 'actor', 'verb', 'type', 'target', 'timestamp', 'unread']

    def get_actor(self, obj):
        if not obj.actor:
            return None

        return {
            "id": obj.actor.id,
            "name": get_user_display_name(obj.actor),  # ← Aquí usas tu función perfecta
            "first_name": obj.actor.first_name or "",
            "last_name": obj.actor.last_name or "",
            "email": obj.actor.email,
            "photo": obj.actor.photo.url if hasattr(obj.actor, 'photo') and obj.actor.photo else None,
        }

    def get_target(self, obj):
        if not obj.target:
            return None
        return {
            "id": obj.target.id,
            "name": getattr(obj.target, "name", str(obj.target)),
            "code": getattr(obj.target, "code", None),
            # puedes añadir más según el tipo de target
        }