import io
import tempfile
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from apps.columns.models import Column
from apps.evidences.models import Evidence
from apps.projects.models import Project
from apps.task.models import Task
from apps.user.models import UserAccount
from core.images import MAX_IMAGE_DIMENSION, MAX_IMAGE_UPLOAD_SIZE
from .models import Comment


class CommentImageTests(APITestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        media_override = override_settings(MEDIA_ROOT=self.media.name)
        media_override.enable()
        self.addCleanup(media_override.disable)

        self.layer = SimpleNamespace(group_send=AsyncMock())
        layer_patch = patch('apps.comments.views.get_channel_layer', return_value=self.layer)
        layer_patch.start()
        self.addCleanup(layer_patch.stop)

        self.owner = UserAccount.objects.create_user(
            'owner@example.com', 'Owner', 'User', 'password', is_active=True
        )
        self.outsider = UserAccount.objects.create_user(
            'outsider@example.com', 'Other', 'User', 'password', is_active=True
        )
        now = timezone.now()
        self.project = Project.objects.create(
            name='Images', description='Comment images', in_charge=self.owner,
            start_date=now, end_date=now + timedelta(days=2),
        )
        self.column = Column.objects.create(name='Open', project=self.project)
        self.task = Task.objects.create(
            column=self.column, project=self.project, in_charge=self.owner,
            name='Image task', description='Image task', start_date=now,
            end_date=now + timedelta(days=1),
        )
        self.evidence = Evidence.objects.create(task=self.task, comment='Evidence')
        self.client.force_authenticate(self.owner)

    @staticmethod
    def jpeg_upload(name='comment.jpg', size=(3000, 1500), pad_to=None):
        image = Image.effect_noise(size, 80).convert('RGB')
        data = io.BytesIO()
        image.save(data, 'JPEG', quality=95)
        payload = data.getvalue()
        if pad_to is not None:
            if len(payload) > pad_to:
                raise AssertionError('Fixture is larger than requested padded size')
            payload += b'\0' * (pad_to - len(payload))
        return SimpleUploadedFile(name, payload, content_type='image/jpeg'), len(payload)

    def test_image_only_comment_and_reply_are_persisted_and_emitted(self):
        upload, original_size = self.jpeg_upload()
        response = self.client.post(
            '/api/comments/',
            {'evidence_id': self.evidence.pk, 'text': '', 'image': upload},
            format='multipart',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNotNone(response.data['image_url'])
        self.assertNotIn('image', response.data)

        comment = Comment.objects.get(pk=response.data['id'])
        self.assertEqual(comment.text, '')
        self.assertLess(comment.image.size, original_size)
        with Image.open(comment.image.path) as stored:
            self.assertLessEqual(max(stored.size), MAX_IMAGE_DIMENSION)

        event = self.layer.group_send.await_args_list[-1].args[1]
        self.assertEqual(event['action'], 'created')
        self.assertEqual(event['comment']['image_url'], response.data['image_url'])

        image_name = comment.image.name
        updated = self.client.patch(
            f'/api/comments/{comment.pk}/', {'text': 'Edited'}, format='multipart'
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        comment.refresh_from_db()
        self.assertEqual(comment.image.name, image_name)
        self.assertEqual(updated.data['image_url'], response.data['image_url'])
        update_event = self.layer.group_send.await_args_list[-1].args[1]
        self.assertEqual(update_event['action'], 'updated')
        self.assertEqual(update_event['comment']['image_url'], response.data['image_url'])

        reply_upload, _ = self.jpeg_upload('reply.jpg', size=(400, 300))
        reply = self.client.post(
            '/api/comments/',
            {
                'evidence_id': self.evidence.pk,
                'parent_id': comment.pk,
                'image': reply_upload,
            },
            format='multipart',
        )
        self.assertEqual(reply.status_code, 201, reply.data)
        self.assertEqual(Comment.objects.get(pk=reply.data['id']).parent_id, comment.pk)
        self.assertIsNotNone(reply.data['image_url'])

    def test_text_only_flow_remains_supported_and_empty_comment_is_rejected(self):
        text_only = self.client.post(
            '/api/comments/',
            {'evidence_id': self.evidence.pk, 'text': 'Previous flow'},
            format='multipart',
        )
        self.assertEqual(text_only.status_code, 201, text_only.data)
        self.assertIsNone(text_only.data['image_url'])

        empty = self.client.post(
            '/api/comments/',
            {'evidence_id': self.evidence.pk, 'text': '   '},
            format='multipart',
        )
        self.assertEqual(empty.status_code, 400)

    def test_invalid_and_over_limit_images_are_rejected(self):
        invalid = SimpleUploadedFile('invalid.png', b'not an image', content_type='image/png')
        response = self.client.post(
            '/api/comments/',
            {'evidence_id': self.evidence.pk, 'image': invalid},
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)

        too_large, _ = self.jpeg_upload(
            'large.jpg', size=(500, 300), pad_to=MAX_IMAGE_UPLOAD_SIZE + 1
        )
        response = self.client.post(
            '/api/comments/',
            {'evidence_id': self.evidence.pk, 'image': too_large},
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Comment.objects.exists())

    def test_five_mib_is_inclusive(self):
        upload, size = self.jpeg_upload(size=(500, 300), pad_to=MAX_IMAGE_UPLOAD_SIZE)
        self.assertEqual(size, MAX_IMAGE_UPLOAD_SIZE)
        response = self.client.post(
            '/api/comments/',
            {'evidence_id': self.evidence.pk, 'image': upload},
            format='multipart',
        )
        self.assertEqual(response.status_code, 201, response.data)

    def test_project_access_controls_creation_and_protected_image(self):
        upload, _ = self.jpeg_upload(size=(400, 300))
        created = self.client.post(
            '/api/comments/',
            {'evidence_id': self.evidence.pk, 'image': upload},
            format='multipart',
        )
        self.assertEqual(created.status_code, 201, created.data)
        image_url = created.data['image_url']
        media_response = self.client.get(image_url)
        self.assertEqual(media_response.status_code, 200)
        media_response.close()

        self.client.force_authenticate(self.outsider)
        blocked = self.client.post(
            '/api/comments/',
            {'evidence_id': self.evidence.pk, 'text': 'No access'},
            format='multipart',
        )
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(self.client.get(image_url).status_code, 404)
