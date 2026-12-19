import json
from datetime import timedelta
from channels.db import database_sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken
from apps.user.models import UserAccount
from apps.projects.models import Project
from apps.columns.models import Column
from apps.task.models import Task
from apps.evidences.models import Evidence
from apps.notifications.models import Notification
from core.asgi import application


@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}, PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class RealtimeTests(TransactionTestCase):
    def setUp(self):
        self.user = UserAccount.objects.create_user('ws@example.com', 'WS', 'User', 'test', is_active=True)
        self.other = UserAccount.objects.create_user('other@example.com', 'Other', 'User', 'test', is_active=True)
        self.project = Project.objects.create(name='Realtime', description='test', in_charge=self.user)
        column = Column.objects.create(name='Todo', project=self.project)
        task = Task.objects.create(name='Task', description='test', project=self.project, column=column, end_date=timezone.now())
        self.evidence = Evidence.objects.create(task=task, comment='test')
        self.refresh = RefreshToken.for_user(self.user)
        self.token = str(self.refresh.access_token)

    def socket(self, path='/ws/notifications/', token=None, origin='http://localhost:3000'):
        return WebsocketCommunicator(application, path, headers=[(b'origin', origin.encode())], subprotocols=['task.v1', 'bearer.' + (token if token is not None else self.token)])

    async def test_notification_heartbeat_and_project_events(self):
        ws = self.socket()
        self.assertEqual(await ws.connect(), (True, 'task.v1'))
        self.assertEqual((await ws.receive_json_from())['type'], 'unread_notifications')
        await ws.send_json_to({'type': 'ping'})
        self.assertEqual(await ws.receive_json_from(), {'type': 'pong'})
        await get_channel_layer().group_send(f'user_{self.user.id}', {'type': 'send_project_reload', 'data': {'type': 'project_reload'}})
        self.assertEqual((await ws.receive_json_from())['type'], 'project_reload')
        await ws.disconnect()

    async def test_notification_read_state_and_reconnect_snapshot(self):
        await database_sync_to_async(Notification.objects.create)(
            recipient=self.user,
            actor=self.other,
            verb='Pendiente',
            data={'url': f'/projects/{self.project.pk}'},
        )
        ws = self.socket()
        self.assertEqual(await ws.connect(), (True, 'task.v1'))
        snapshot = await ws.receive_json_from()
        self.assertEqual(snapshot['type'], 'unread_notifications')
        self.assertEqual(snapshot['unread_count'], 1)
        self.assertEqual(len(snapshot['notifications']), 1)

        await ws.send_json_to({'action': 'mark_all_read'})
        self.assertEqual(await ws.receive_json_from(), {
            'type': 'notifications_read',
            'unread_count': 0,
        })
        await ws.disconnect()

        reconnected = self.socket()
        self.assertEqual(await reconnected.connect(), (True, 'task.v1'))
        snapshot = await reconnected.receive_json_from()
        self.assertEqual(snapshot['unread_count'], 0)
        self.assertEqual(snapshot['notifications'], [])
        await reconnected.disconnect()

    async def test_invalid_refresh_and_missing_credentials_rejected(self):
        for token in ['', 'malformed', str(self.refresh)]:
            ws = self.socket(token=token)
            self.assertFalse((await ws.connect())[0])
            await ws.disconnect()

    async def test_origin_rejected(self):
        ws = self.socket(origin='https://attacker.example')
        self.assertFalse((await ws.connect())[0])
        await ws.disconnect()

    async def test_expired_token_rejected(self):
        token = self.refresh.access_token
        token.set_exp(lifetime=timedelta(seconds=-1))
        ws = self.socket(token=str(token))
        self.assertFalse((await ws.connect())[0])
        await ws.disconnect()

    async def test_project_membership_required(self):
        for path in [f'/ws/projects/{self.project.pk}/', f'/ws/evidence/{self.evidence.pk}/']:
            other_token = await database_sync_to_async(lambda: str(RefreshToken.for_user(self.other).access_token))()
            ws = self.socket(path, other_token)
            self.assertFalse((await ws.connect())[0])
            await ws.disconnect()

    async def test_project_and_comment_delivery(self):
        for path, group, event, expected in [
            (f'/ws/projects/{self.project.pk}/', f'project_{self.project.pk}', {'type': 'send_project_reload', 'data': {'type': 'project_reload'}}, 'project_reload'),
            (f'/ws/evidence/{self.evidence.pk}/', f'evidence_{self.evidence.pk}', {'type': 'comment_event', 'action': 'deleted', 'comment_id': 1}, 'deleted'),
        ]:
            ws = self.socket(path)
            self.assertTrue((await ws.connect())[0])
            await ws.receive_json_from()
            await get_channel_layer().group_send(group, event)
            self.assertEqual((await ws.receive_json_from())['type'], expected)
            await ws.disconnect()

    async def test_permission_revocation_while_connected(self):
        ws = self.socket(f'/ws/projects/{self.project.pk}/')
        self.assertTrue((await ws.connect())[0])
        await ws.receive_json_from()
        await database_sync_to_async(lambda: Project.objects.filter(pk=self.project.pk).update(in_charge=self.other))()
        await database_sync_to_async(lambda: self.project.assign.remove(self.user))()
        await ws.send_json_to({'type': 'ping'})
        self.assertEqual((await ws.receive_output())['code'], 4403)
        await ws.disconnect()

    async def test_malformed_messages_close_cleanly(self):
        ws = self.socket()
        await ws.connect()
        await ws.receive_json_from()
        await ws.send_to(text_data='not json')
        self.assertEqual((await ws.receive_output())['code'], 1008)
        await ws.disconnect()

    async def test_invitation_requires_auth_and_sends_no_personal_data(self):
        ws = self.socket('/ws/invitations/ABCDEF1234/')
        self.assertTrue((await ws.connect())[0])
        await get_channel_layer().group_send('invite_ABCDEF1234', {'type': 'send_invitation_update', 'data': {'user': {'email': 'private'}}})
        self.assertEqual(await ws.receive_json_from(), {'type': 'invitation_update'})
        await ws.disconnect()
