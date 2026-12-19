from datetime import timedelta
from unittest.mock import patch
from io import BytesIO

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.columns.models import Column
from apps.evidences.models import Evidence
from apps.files.models import File
from apps.projects.models import Project
from apps.tags.models import Tag
from apps.task.models import Task
from apps.user.models import UserAccount


class ProjectIsolationTests(TestCase):
    def setUp(self):
        self.owner = UserAccount.objects.create_user('owner@example.com', 'Owner', 'One', 'password', is_active=True)
        self.other = UserAccount.objects.create_user('other@example.com', 'Other', 'Two', 'password', is_active=True)
        self.project = Project.objects.create(name='Private', description='Private', in_charge=self.owner)
        self.column = Column.objects.create(name='Todo', project=self.project)
        self.tag = Tag.objects.create(name='Secret', project=self.project)
        self.task = Task.objects.create(
            name='Secret task', description='Private', column=self.column,
            project=self.project, end_date=timezone.now() + timedelta(days=1),
        )
        self.evidence = Evidence.objects.create(task=self.task, comment='Private')
        self.client = APIClient()
        self.client.force_authenticate(self.other)

    def test_other_user_cannot_read_project_objects(self):
        for endpoint in ('tasks', 'columns', 'tags', 'evidences'):
            response = self.client.get(f'/api/{endpoint}/')
            self.assertEqual(response.status_code, 200, endpoint)
            self.assertEqual(len(response.data['results']), 0, endpoint)
        for endpoint, pk in (
            ('tasks', self.task.pk), ('columns', self.column.pk),
            ('tags', self.tag.pk), ('evidences', self.evidence.pk),
        ):
            self.assertEqual(self.client.get(f'/api/{endpoint}/{pk}/').status_code, 404, endpoint)

    def test_other_user_cannot_link_private_objects(self):
        self.assertEqual(self.client.post('/api/tags/', {
            'name': 'Injected', 'color': '#ffffff', 'project': self.project.pk,
        }).status_code, 403)
        self.assertEqual(self.client.post('/api/evidences/', {
            'task': self.task.pk, 'comment': 'Injected',
        }).status_code, 403)

    def test_project_files_and_media_require_access(self):
        self.assertEqual(self.client.get(f'/api/projects/{self.project.pk}/files/').status_code, 404)
        self.assertEqual(self.client.get('/media/unknown/file.pdf').status_code, 404)
        self.client.force_authenticate(user=None)
        self.assertIn(self.client.get('/media/unknown/file.pdf').status_code, (401, 403))

    def test_media_file_is_served_only_to_project_member(self):
        document = File.objects.create(
            evidence=self.evidence, user=self.owner,
            file='owner@example.com/evidence_files/report.pdf',
        )
        url = document.file.url
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_authenticate(self.owner)
        with patch('django.db.models.fields.files.FieldFile.open', return_value=BytesIO(b'%PDF-test')):
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content), b'%PDF-test')

    def test_move_rejects_column_from_another_project(self):
        other_project = Project.objects.create(name='Other', description='Other', in_charge=self.other)
        other_column = Column.objects.create(name='Other column', project=other_project)
        self.client.force_authenticate(self.owner)
        response = self.client.patch(
            f'/api/tasks/{self.task.pk}/move/',
            {'column': other_column.pk, 'position': 0},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.task.refresh_from_db()
        self.assertEqual(self.task.column_id, self.column.pk)

    @patch('apps.task.views.notify_task_update')
    @patch('apps.task.views.notify_project_reload')
    def test_move_updates_status_and_history(self, _reload, _notify):
        completed = Column.objects.create(name='Done', project=self.project)
        self.client.force_authenticate(self.owner)
        response = self.client.patch(
            f'/api/tasks/{self.task.pk}/move/',
            {'column': completed.pk, 'position': 0},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.COMPLETED)
        self.assertEqual(self.task.column_id, completed.pk)
        self.assertTrue(self.task.changes.filter(change_type='move').exists())

    @patch('apps.projects.views.notify_assigned_users')
    @patch('apps.projects.views.ProjectViewSet._notify_project_update')
    def test_project_creation_keeps_nested_tags(self, _broadcast, _notify):
        self.client.force_authenticate(self.owner)
        response = self.client.post('/api/projects/', {
            'name': 'Created', 'description': 'Created',
            'in_charge_id': self.other.pk, 'assign': [],
            'tags': [{'name': 'Blue', 'color': '#0000ff'}],
        }, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        project = Project.objects.get(name='Created')
        self.assertEqual(project.in_charge_id, self.owner.pk)
        self.assertTrue(project.project_tags.filter(name='Blue').exists())
