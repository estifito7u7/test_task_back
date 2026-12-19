from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.columns.models import Column
from apps.projects.models import Project
from apps.tags.models import Tag
from apps.user.models import UserAccount
from apps.task.models import Task


class TaskHistorySnapshotTests(TestCase):
    def setUp(self):
        self.owner = UserAccount.objects.create_user(
            'owner@example.com', 'Owner', 'One', 'password', is_active=True,
        )
        self.assignee = UserAccount.objects.create_user(
            'assignee@example.com', 'Assigned', 'User', 'password', is_active=True,
        )
        self.project = Project.objects.create(
            name='Project', description='History test', in_charge=self.owner,
        )
        self.column = Column.objects.create(name='To do', project=self.project)
        self.task = Task.objects.create(
            name='Task before edit',
            description='Original description',
            column=self.column,
            project=self.project,
            end_date=timezone.now() + timedelta(days=2),
        )
        self.task.assign.add(self.owner)
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    @patch('apps.notifications.events.notify_task_assignments')
    @patch('apps.task.views.notify_task_update')
    @patch('apps.task.views.notify_project_reload')
    def test_edit_history_includes_changed_fields_and_relations(
        self, _reload, _notify_update, _notify_assignments,
    ):
        tag = Tag.objects.create(
            name='Review', color='#123456', project=self.project,
        )
        dependency = Task.objects.create(
            name='Prerequisite',
            description='Dependency',
            column=self.column,
            project=self.project,
            end_date=timezone.now() + timedelta(days=3),
        )
        new_start = timezone.now()
        new_end = timezone.now() + timedelta(days=5)

        response = self.client.patch(
            f'/api/tasks/{self.task.pk}/',
            {
                'name': 'Task after edit',
                'description': 'Updated description',
                'priority': Task.HIGH,
                'start_date': new_start.isoformat(),
                'end_date': new_end.isoformat(),
                'duration': 5,
                'progress': 35,
                'is_evidence': True,
                'assign': [self.assignee.pk],
                'tags': [tag.pk],
                'dependencies': [dependency.pk],
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200, response.data)
        change = self.task.changes.get(change_type='edit')
        expected_snapshot_fields = {
            'id', 'name', 'description', 'content', 'status', 'priority',
            'column', 'column_name', 'position', 'start_date', 'end_date',
            'date_created', 'duration', 'progress', 'is_evidence', 'active',
            'open', 'project', 'project_name', 'parent', 'in_charge',
            'assign', 'tags', 'dependencies',
        }
        self.assertTrue(expected_snapshot_fields.issubset(change.after_data))
        self.assertEqual(change.before_data['name'], 'Task before edit')
        self.assertEqual(change.after_data['name'], 'Task after edit')
        self.assertEqual(change.after_data['description'], 'Updated description')
        self.assertEqual(change.after_data['priority'], Task.HIGH)
        self.assertEqual(change.after_data['duration'], 5)
        self.assertEqual(change.after_data['progress'], 35)
        self.assertTrue(change.after_data['is_evidence'])
        self.assertEqual(change.after_data['assign'][0]['id'], self.assignee.pk)
        self.assertEqual(change.after_data['tags'][0]['name'], 'Review')
        self.assertEqual(
            change.after_data['dependencies'][0]['name'], 'Prerequisite',
        )
        self.assertEqual(change.before_data['assign'][0]['id'], self.owner.pk)
        self.assertEqual(change.before_data['tags'], [])
        self.assertEqual(change.before_data['dependencies'], [])

    def test_api_rejects_invalid_duration_and_progress(self):
        for invalid_values in (
            {'duration': 0},
            {'duration': 1.5},
            {'progress': -1},
            {'progress': 101},
        ):
            response = self.client.patch(
                f'/api/tasks/{self.task.pk}/',
                invalid_values,
                format='json',
            )
            self.assertEqual(response.status_code, 400, response.data)

        self.assertFalse(self.task.changes.filter(change_type='edit').exists())
