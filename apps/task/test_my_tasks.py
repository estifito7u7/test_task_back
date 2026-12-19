from datetime import timedelta
from django.utils import timezone
from django.test import override_settings
from rest_framework.test import APITestCase
from apps.user.models import UserAccount
from apps.projects.models import Project
from apps.columns.models import Column
from .models import Task


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MyTasksTests(APITestCase):
    def setUp(self):
        self.user = UserAccount.objects.create_user('mine@example.com', 'My', 'User', 'test-pass', is_active=True)
        self.other = UserAccount.objects.create_user('other@example.com', 'Other', 'User', 'test-pass', is_active=True)
        self.project = Project.objects.create(name='Portal', description='Test', in_charge=self.user)
        self.column = Column.objects.create(name='Todo', project=self.project)
        self.client.force_authenticate(self.user)

    def task(self, **kwargs):
        values = dict(name='Design', description='Test', project=self.project, column=self.column, end_date=timezone.now() + timedelta(days=2))
        values.update(kwargs)
        task = Task.objects.create(**values)
        task.assign.add(self.user)
        return task

    def get_tasks(self, **params):
        return self.client.get('/api/tasks/my-tasks/', params)

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.get_tasks().status_code, 401)

    def test_project_and_task_creation_timestamps_are_timezone_aware_utc(self):
        project = Project.objects.create(
            name='Timezone project',
            description='UTC timestamp test',
            in_charge=self.user,
        )
        task = self.task(project=project, column=Column.objects.create(
            name='Timezone tasks',
            project=project,
        ))

        self.assertTrue(timezone.is_aware(project.date_created))
        self.assertTrue(timezone.is_aware(task.date_created))
        self.assertEqual(project.date_created.utcoffset(), timedelta(0))
        self.assertEqual(task.date_created.utcoffset(), timedelta(0))

    def test_scope_and_summary_do_not_leak_other_users_or_projects(self):
        mine = self.task()
        not_mine = self.task()
        not_mine.assign.set([self.other])
        self.task(active=False)
        hidden = Project.objects.create(name='Private', description='Test', in_charge=self.other)
        hidden_column = Column.objects.create(name='Hidden', project=hidden)
        self.task(project=hidden, column=hidden_column)
        response = self.get_tasks()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([item['id'] for item in response.data['results']], [mine.id])
        self.assertEqual(response.data['summary']['total'], 1)
        self.assertEqual(response.data['projects'], [{'id': self.project.id, 'name': 'Portal'}])

    def test_server_pagination_and_metadata(self):
        for _ in range(9):
            self.task()
        response = self.get_tasks()
        self.assertEqual(response.data['count'], 9)
        self.assertEqual(len(response.data['results']), 8)
        self.assertEqual(len(self.get_tasks(page=2).data['results']), 1)
        self.assertEqual(response.data['results'][0]['projectName'], 'Portal')
        self.assertEqual(response.data['results'][0]['columnName'], 'Todo')

    def test_filters_and_summary(self):
        overdue = self.task(priority='High', end_date=timezone.now() - timedelta(days=1))
        self.task(status='Completed', end_date=timezone.now() - timedelta(days=1))
        self.task(status='In_Progress', priority='Low')
        response = self.get_tasks(due='overdue', priority='High', search='Design Portal')
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['id'], overdue.id)
        self.assertTrue(response.data['results'][0]['isOverdue'])
        self.assertEqual(response.data['summary']['total'], 3)
        self.assertEqual(response.data['summary']['overdue'], 1)
        self.assertEqual(response.data['summary']['completed'], 1)

    def test_validation_and_project_filter(self):
        self.task()
        for params in [{'ordering': 'password'}, {'status': 'bad'}, {'project': '-1'}, {'due': 'bad'}]:
            self.assertEqual(self.get_tasks(**params).status_code, 400)
        self.assertEqual(self.get_tasks(project=99999).data['count'], 0)

    def test_priority_order_and_inactive_project(self):
        self.task(priority='Low')
        high = self.task(priority='High')
        self.assertEqual(self.get_tasks(ordering='priority').data['results'][0]['id'], high.id)
        self.project.active = False
        self.project.save()
        self.assertEqual(self.get_tasks().data['count'], 0)
