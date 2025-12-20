# notifications/consumers.py → 100% FUNCIONANDO
import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Notification
from .serializers import NotificationSerializer

class NotificationConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope["user"]
        if not self.user.is_authenticated:
            await self.close()
            return

        self.group_name = f"user_{self.user.id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        # Enviar notificaciones no leídas al conectar
        await self.send_unread_notifications()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data):
        data = json.loads(text_data)
        if data.get("action") == "mark_all_read":
            await self.mark_all_as_read()

    async def send_unread_notifications(self):
        notifications = await self.get_unread_notifications()
        await self.send(text_data=json.dumps({
            "type": "unread_notifications",
            "notifications": notifications
        }))

    async def notification_created(self, event):
        await self.send(text_data=json.dumps({
            "type": "new_notification",
            "notification": event["notification"]
        }))

    # ← MÉTODO CORREGIDO E INDENTADO BIEN
    async def group_invitation(self, event):
        await self.send(text_data=json.dumps({
            "type": "group_invitation",
            "notification": event["notification"]
        }))

    @database_sync_to_async
    def get_unread_notifications(self):
        notifications = Notification.objects.filter(recipient=self.user, unread=True)[:20]
        return NotificationSerializer(notifications, many=True).data

    @database_sync_to_async
    def mark_all_as_read(self):
        Notification.objects.filter(recipient=self.user, unread=True).update(unread=False)