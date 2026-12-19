from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from unittest.mock import patch

from apps.columns.models import Column
from apps.comments.models import Comment
from apps.evidences.models import Evidence
from apps.projects.models import Project
from apps.task.models import Task
from apps.user.models import UserAccount
from apps.notifications.events import notify_comment, notify_project_assignments, notify_task_assignments
from apps.notifications.models import Notification
from apps.notifications.utils import send_notification


@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}},
                   PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class NotificationTests(TestCase):
    def setUp(self):
        self.owner = UserAccount.objects.create_user('owner-notify@example.com', 'Owner', 'One', 'pass', is_active=True)
        self.member = UserAccount.objects.create_user('member-notify@example.com', 'Member', 'Two', 'pass', is_active=True)
        self.outsider = UserAccount.objects.create_user('outsider-notify@example.com', 'Other', 'Three', 'pass', is_active=True)
        self.project = Project.objects.create(name='Proyecto', description='Prueba', in_charge=self.owner)
        self.project.assign.add(self.member)
        column = Column.objects.create(name='Pendiente', project=self.project)
        self.task = Task.objects.create(name='Tarea', description='Prueba', project=self.project, column=column,
                                        end_date=timezone.now() + timedelta(days=1))
        self.task.assign.add(self.member)
        self.evidence = Evidence.objects.create(task=self.task, comment='Prueba')
        self.client = APIClient()

    def test_assignments_only_notify_new_recipient(self):
        notify_project_assignments(self.project, self.owner)
        notify_project_assignments(self.project, self.owner)
        notify_task_assignments(self.task, self.owner)
        notify_task_assignments(self.task, self.owner)
        notify_task_assignments(self.task, self.owner, {self.member.pk})
        self.assertEqual(Notification.objects.filter(recipient=self.member).count(), 2)
        self.assertFalse(Notification.objects.filter(recipient=self.owner).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.outsider).exists())

    def test_comments_notify_members_and_reply_author(self):
        collaborator = UserAccount.objects.create_user(
            'collaborator-notify@example.com', 'Collab', 'User', 'pass', is_active=True,
        )
        self.project.assign.add(collaborator)
        parent = Comment.objects.create(evidence=self.evidence, user=self.owner, text='Primero')
        reply = Comment.objects.create(evidence=self.evidence, user=self.member, parent=parent, text='Respuesta')
        notify_comment(reply)
        notify_comment(reply)
        self.assertEqual(Notification.objects.get(recipient=self.owner).type, 'comment_reply')
        self.assertFalse(Notification.objects.filter(recipient=self.member).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.outsider).exists())
        self.assertFalse(Notification.objects.filter(recipient=collaborator).exists())

    def test_top_level_comment_notifies_active_project_members_once(self):
        collaborator = UserAccount.objects.create_user(
            'active-collaborator@example.com', 'Active', 'Member', 'pass', is_active=True,
        )
        self.project.assign.add(collaborator)
        self.member.is_active = False
        self.member.save(update_fields=['is_active'])
        comment = Comment.objects.create(evidence=self.evidence, user=self.owner, text='Actualización')
        notify_comment(comment)
        notify_comment(comment)
        self.assertFalse(Notification.objects.filter(recipient=self.member).exists())
        self.assertEqual(Notification.objects.filter(recipient=collaborator).count(), 1)

    def test_list_count_and_read_are_private(self):
        notify_project_assignments(self.project, self.owner)
        item = Notification.objects.get(recipient=self.member)
        self.assertEqual(self.client.get('/api/notifications/').status_code, 401)
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get('/api/notifications/').data['count'], 0)
        self.assertEqual(self.client.post(f'/api/notifications/{item.pk}/read/').status_code, 404)
        self.client.force_authenticate(self.member)
        response = self.client.get('/api/notifications/')
        self.assertEqual(response.data['unread_count'], 1)
        self.assertEqual(response.data['results'][0]['data']['project_id'], self.project.pk)
        self.assertEqual(self.client.post(f'/api/notifications/{item.pk}/read/').data['unread_count'], 0)
        self.assertEqual(self.client.get('/api/notifications/').data['unread_count'], 0)

    def test_read_all_is_idempotent(self):
        Notification.objects.bulk_create([
            Notification(recipient=self.member, verb='Uno'),
            Notification(recipient=self.member, verb='Dos'),
            Notification(recipient=self.outsider, verb='Privado'),
        ])
        self.client.force_authenticate(self.member)
        with self.captureOnCommitCallbacks(execute=True):
            first = self.client.post('/api/notifications/read-all/')
            second = self.client.post('/api/notifications/read-all/')
        self.assertEqual(first.data, {'unread_count': 0})
        self.assertEqual(second.data, {'unread_count': 0})
        self.assertFalse(Notification.objects.filter(recipient=self.member, unread=True).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.outsider, unread=True).exists())

    def test_realtime_failure_does_not_lose_persisted_notification(self):
        class BrokenLayer:
            async def group_send(self, *args, **kwargs):
                raise ConnectionError('redis unavailable')

        with patch('apps.notifications.utils.get_channel_layer', return_value=BrokenLayer()):
            with self.assertLogs('apps.notifications.utils', level='ERROR'):
                with self.captureOnCommitCallbacks(execute=True):
                    notification = send_notification(
                        self.member,
                        self.owner,
                        'Persistir aunque Redis falle',
                        event_key='redis-failure-test',
                    )
        self.assertTrue(Notification.objects.filter(pk=notification.pk).exists())

    def test_read_broadcasts_state_without_exposing_other_users(self):
        notify_project_assignments(self.project, self.owner)
        item = Notification.objects.get(recipient=self.member)
        layer = get_channel_layer()
        channel = async_to_sync(layer.new_channel)()
        async_to_sync(layer.group_add)(f'user_{self.member.pk}', channel)
        self.client.force_authenticate(self.member)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(f'/api/notifications/{item.pk}/read/')

        self.assertEqual(response.status_code, 200)
        event = async_to_sync(layer.receive)(channel)
        self.assertEqual(event['type'], 'notification_state_changed')
        self.assertEqual(event['data'], {
            'type': 'notification_read',
            'notification_id': item.pk,
            'unread_count': 0,
        })

    def test_pagination_and_actor_deletion_preserve_contract_and_history(self):
        for index in range(31):
            Notification.objects.create(
                recipient=self.member,
                actor=self.owner,
                verb=f'Evento {index}',
                data={'url': f'/events/{index}'},
            )
        self.client.force_authenticate(self.member)
        page_one = self.client.get('/api/notifications/?page=1').data
        page_two = self.client.get('/api/notifications/?page=2').data
        self.assertEqual((len(page_one['results']), page_one['count'], page_one['page']), (30, 31, 1))
        self.assertEqual((len(page_two['results']), page_two['count'], page_two['page']), (1, 31, 2))
        self.assertIn('url', page_one['results'][0]['data'])

        self.owner.delete()
        self.assertEqual(Notification.objects.filter(recipient=self.member).count(), 31)
        self.assertTrue(Notification.objects.filter(recipient=self.member, actor__isnull=True).exists())
