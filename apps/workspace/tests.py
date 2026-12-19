from datetime import timedelta

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.columns.models import Column
from apps.projects.models import Project
from apps.task.models import Task
from apps.task.models import TaskChange
from apps.evidences.models import Evidence
from apps.comments.models import Comment
from apps.user.models import UserAccount


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class WorkspaceProjectsTests(APITestCase):
    def setUp(self):
        self.user = UserAccount.objects.create_user('lead@example.com', 'Lead', 'User', 'test-pass', is_active=True)
        self.other = UserAccount.objects.create_user('other-lead@example.com', 'Other', 'User', 'test-pass', is_active=True)
        self.project = Project.objects.create(name='Portal', description='Delivery', in_charge=self.user)
        self.column = Column.objects.create(name='Todo', project=self.project)
        self.client.force_authenticate(self.user)

    def task(self, **kwargs):
        values = dict(name='Task', description='Test', project=self.project, column=self.column,
                      end_date=timezone.now() + timedelta(days=14))
        values.update(kwargs)
        return Task.objects.create(**values)

    def test_scope_progress_and_attention_use_all_project_tasks(self):
        self.task(status=Task.COMPLETED)
        self.task(end_date=timezone.now() - timedelta(days=1))
        self.task(end_date=timezone.now() + timedelta(days=2))
        self.task(active=False)
        self.project.assign.add(self.other)
        Project.objects.create(name='Hidden', description='Private', in_charge=self.other)

        response = self.client.get('/api/workspace/projects/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['count'], 1)
        project = response.data['results'][0]
        self.assertEqual(project['id'], self.project.id)
        self.assertEqual(project['totalTasks'], 3)
        self.assertEqual(project['completedTasks'], 1)
        self.assertEqual(project['progress'], 33)
        self.assertEqual(project['overdueTasks'], 1)
        self.assertEqual(project['dueSoonTasks'], 1)
        self.assertEqual(project['teamSize'], 2)
        self.assertEqual(project['attention'], 'overdue')
        self.assertNotIn('columns', project)

    def test_filters_and_authentication(self):
        self.task(end_date=timezone.now() + timedelta(days=2))
        self.assertEqual(self.client.get('/api/workspace/projects/', {'attention': 'overdue'}).data['count'], 0)
        self.assertEqual(self.client.get('/api/workspace/projects/', {'attention': 'upcoming'}).data['count'], 1)
        self.assertEqual(self.client.get('/api/workspace/projects/', {'search': 'missing'}).data['count'], 0)
        self.project.active = False
        self.project.save()
        self.assertEqual(self.client.get('/api/workspace/projects/', {'active': 'true'}).data['count'], 0)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get('/api/workspace/projects/').status_code, 401)

    def test_details_include_members_activity_and_respect_project_scope(self):
        completed = self.task(name='Diseño', status=Task.COMPLETED)
        completed.assign.add(self.other)
        overdue = self.task(name='Entrega', end_date=timezone.now() - timedelta(days=1))
        overdue.assign.add(self.other)
        self.project.assign.add(self.other)
        self.other.last_seen_at = timezone.now() - timedelta(hours=3)
        self.other.save(update_fields=['last_seen_at'])
        TaskChange.objects.create(task=completed, change_type='edit', before_data={}, after_data={})
        evidence = Evidence.objects.create(task=overdue, comment='Revisión')
        Comment.objects.create(evidence=evidence, user=self.other, text='Listo para revisar')
        hidden = Project.objects.create(name='Private', description='Test', in_charge=self.other)

        response = self.client.get(f'/api/workspace/projects/{self.project.pk}/details/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['project']['totalTasks'], 2)
        self.assertEqual(response.data['project']['progress'], 50)
        self.assertEqual(response.data['project']['overdueTasks'], 1)
        self.assertEqual(len(response.data['participants']), 2)
        participant = next(item for item in response.data['participants'] if item['id'] == self.other.pk)
        self.assertEqual(participant['assignedTasks'], 2)
        self.assertEqual(participant['completedTasks'], 1)
        self.assertEqual(participant['lastSeenSource'], 'activity')
        self.assertEqual({item['kind'] for item in response.data['activity']}, {'task', 'comment'})
        self.assertEqual(self.client.get(f'/api/workspace/projects/{hidden.pk}/details/').status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(f'/api/workspace/projects/{self.project.pk}/details/').status_code, 401)

    def test_authenticated_request_records_last_activity(self):
        self.client.force_authenticate(None)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.user)}')
        response = self.client.get(f'/api/workspace/projects/{self.project.pk}/details/')
        self.assertEqual(response.status_code, 200, response.data)
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_seen_at)
