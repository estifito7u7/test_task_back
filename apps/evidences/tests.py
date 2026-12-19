from datetime import timedelta

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.columns.models import Column
from apps.comments.models import Comment
from apps.projects.models import Project
from apps.task.models import Task
from apps.user.models import UserAccount
from .models import Evidence


class EvidenceCommentsCountTests(APITestCase):
    def setUp(self):
        self.owner = UserAccount.objects.create_user(
            'evidence-owner@example.com', 'Evidence', 'Owner', 'password', is_active=True
        )
        self.other = UserAccount.objects.create_user(
            'evidence-other@example.com', 'Other', 'Owner', 'password', is_active=True
        )
        now = timezone.now()
        self.project = Project.objects.create(
            name='Visible', description='Visible project', in_charge=self.owner,
            date_created=now, start_date=now, end_date=now + timedelta(days=2),
        )
        column = Column.objects.create(name='Open', project=self.project)
        self.task = Task.objects.create(
            column=column, project=self.project, in_charge=self.owner,
            name='Count comments', description='Count comments', date_created=now,
            start_date=now, end_date=now + timedelta(days=1),
        )
        self.first = Evidence.objects.create(task=self.task, comment='First')
        self.second = Evidence.objects.create(task=self.task, comment='Second')
        root = Comment.objects.create(evidence=self.first, user=self.owner, text='Root')
        Comment.objects.create(evidence=self.first, user=self.owner, text='Reply', parent=root)
        Comment.objects.create(evidence=self.first, user=self.owner, text='Second root')

        hidden_project = Project.objects.create(
            name='Hidden', description='Hidden project', in_charge=self.other,
            date_created=now, start_date=now, end_date=now + timedelta(days=2),
        )
        hidden_column = Column.objects.create(name='Hidden', project=hidden_project)
        hidden_task = Task.objects.create(
            column=hidden_column, project=hidden_project, in_charge=self.other,
            name='Hidden', description='Hidden', date_created=now,
            start_date=now, end_date=now + timedelta(days=1),
        )
        hidden_evidence = Evidence.objects.create(task=hidden_task, comment='Hidden')
        Comment.objects.create(evidence=hidden_evidence, user=self.other, text='Hidden')
        self.client.force_authenticate(self.owner)

    def test_initial_evidence_load_counts_roots_and_replies_without_thread_queries(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get('/api/evidences/', {'task_id': self.task.pk})

        self.assertEqual(response.status_code, 200, response.data)
        items = {item['id']: item for item in response.data['results']}
        self.assertEqual(items[self.first.pk]['comments_count'], 3)
        self.assertEqual(items[self.second.pk]['comments_count'], 0)
        self.assertEqual(set(items), {self.first.pk, self.second.pk})

        sql = '\n'.join(query['sql'] for query in queries.captured_queries)
        self.assertIn('COUNT(', sql.upper())
        self.assertNotIn('FROM "COMMENTS_COMMENT"', sql.upper())
