from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.notifications.models import Notification
from apps.user.models import UserAccount
from .models import Group, GroupInvitation


@override_settings(
    CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}},
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class GroupNotificationTests(TestCase):
    def setUp(self):
        self.owner = UserAccount.objects.create_user(
            'group-owner@example.com', 'Group', 'Owner', 'pass', is_active=True,
        )
        self.invited = UserAccount.objects.create_user(
            'group-invited@example.com', 'Group', 'Invited', 'pass', is_active=True,
        )
        self.member = UserAccount.objects.create_user(
            'group-member@example.com', 'Group', 'Member', 'pass', is_active=True,
        )
        self.group = Group.objects.create(name='Equipo', created_by=self.owner)
        self.group.members.add(self.owner, self.member)
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def test_invitation_retry_is_idempotent_and_rejected_invitation_can_be_resent(self):
        url = f'/api/groups/{self.group.pk}/invite_member/'
        payload = {'user_id': self.invited.pk}
        self.assertEqual(self.client.post(url, payload).status_code, 200)
        self.assertEqual(self.client.post(url, payload).status_code, 200)
        self.assertEqual(GroupInvitation.objects.count(), 1)
        self.assertEqual(Notification.objects.filter(recipient=self.invited).count(), 1)

        invitation = GroupInvitation.objects.get()
        invitation.accepted = False
        invitation.expires_at = timezone.now() - timedelta(minutes=1)
        invitation.save(update_fields=['accepted', 'expires_at'])
        self.assertEqual(self.client.post(url, payload).status_code, 200)
        invitation.refresh_from_db()
        self.assertIsNone(invitation.accepted)
        self.assertGreater(invitation.expires_at, timezone.now())
        self.assertEqual(Notification.objects.filter(recipient=self.invited).count(), 2)

    @patch('apps.groups.views.broadcast_ws')
    def test_group_deletion_broadcasts_to_every_member(self, broadcast):
        response = self.client.delete(f'/api/groups/{self.group.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual({call.args[0] for call in broadcast.call_args_list}, {
            self.owner.pk,
            self.member.pk,
        })
