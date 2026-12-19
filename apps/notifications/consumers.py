# notifications/consumers.py → 100% FUNCIONANDO
import json
from core.realtime import RealtimeConsumer
from channels.db import database_sync_to_async
from .models import Notification
from .serializers import NotificationSerializer
class NotificationConsumer(RealtimeConsumer):

    async def connect(self):
        self.user = self.scope["user"]
        if await self.join(f"user_{self.user.pk}"):
            await self.send_unread_notifications()

    async def send_unread_notifications(self):
        snapshot = await self.get_unread_notifications()

        await self.send(text_data=json.dumps({

            "type": "unread_notifications",

            "notifications": snapshot['notifications'],

            "unread_count": snapshot['unread_count'],

        }))


    async def notification_created(self, event):

        await self.send(text_data=json.dumps({

            "type": "new_notification",

            "notification": event["notification"]

        }))


    async def group_invitation(self, event):

        await self.send(text_data=json.dumps({

            "type": "group_invitation",

            "notification": event["notification"]

        }))


    async def ws_message(self, event):

        await self.send(text_data=json.dumps({

            "type": "groups_updated",

            "data": event["data"]

        }))

    async def notification_state_changed(self, event):
        await self.send(text_data=json.dumps(event['data']))

    async def after_mark_all_as_read(self):
        await self.channel_layer.group_send(
            self.joined_group,
            {
                'type': 'notification_state_changed',
                'data': {'type': 'notifications_read', 'unread_count': 0},
            },
        )



    @database_sync_to_async
    def get_unread_notifications(self):

        queryset = Notification.objects.filter(
            recipient=self.user,
            unread=True
        )
        notifications = queryset[:30]

        return {
            'notifications': NotificationSerializer(notifications, many=True).data,
            'unread_count': queryset.count(),
        }


    @database_sync_to_async
    def mark_all_as_read(self):
        updated = Notification.objects.filter(
            recipient=self.user,
            unread=True
        ).update(unread=False)
        return updated
