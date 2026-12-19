from django.test import TestCase

from datetime import timedelta
from django.utils import timezone
from rest_framework.test import APITestCase
from apps.columns.models import Column
from apps.projects.models import Project
from apps.task.models import Task
from apps.user.models import UserAccount
from .models import TaskReviewDecision


class ApprovalFlowTests(APITestCase):
    def setUp(self):
        self.owner = UserAccount.objects.create_user('review-owner@example.com', 'Owner', 'One', 'pass', is_active=True)
        self.member = UserAccount.objects.create_user('review-member@example.com', 'Member', 'Two', 'pass', is_active=True)
        self.project = Project.objects.create(name='Review', description='Test', in_charge=self.owner)
        self.project.assign.add(self.member)
        column = Column.objects.create(name='Done', project=self.project)
        self.task = Task.objects.create(name='Deliverable', description='Test', project=self.project, column=column,
                                        status=Task.COMPLETED, end_date=timezone.now() + timedelta(days=1))

    def test_only_owner_can_decide_and_rejection_needs_reason(self):
        url = '/api/review-tasks/save/'
        payload = {'project_id': self.project.pk, 'good_task_ids': [], 'bad_task_ids': [self.task.pk]}
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.post(url, payload, format='json').status_code, 403)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(url, payload, format='json').status_code, 400)
        payload['reasons'] = {str(self.task.pk): 'Falta la evidencia'}
        self.assertEqual(self.client.post(url, payload, format='json').status_code, 200)
        decision = TaskReviewDecision.objects.get(task=self.task)
        self.assertEqual(decision.status, TaskReviewDecision.CHANGES_REQUESTED)
        self.assertEqual(decision.reviewer, self.owner)
        self.assertIsNotNone(decision.reviewed_at)
        self.assertEqual(self.client.get(f'/api/project/{self.project.pk}/tasks/').data['decisions'][self.task.pk]['reason'], 'Falta la evidencia')
        payload = {'project_id': self.project.pk, 'good_task_ids': [self.task.pk], 'bad_task_ids': []}
        self.assertEqual(self.client.post(url, payload, format='json').status_code, 200)
        decision.refresh_from_db()
        self.assertEqual(decision.status, TaskReviewDecision.APPROVED)
        self.assertEqual(decision.reason, '')

    def test_assignee_can_resubmit_requested_changes(self):
        TaskReviewDecision.objects.create(task=self.task, status=TaskReviewDecision.CHANGES_REQUESTED,
                                          reason='Falta evidencia', reviewer=self.owner, reviewed_at=timezone.now())
        self.task.assign.add(self.member)
        self.client.force_authenticate(self.member)
        response = self.client.post(f'/api/review-tasks/{self.task.pk}/resubmit/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(TaskReviewDecision.objects.get(task=self.task).status, TaskReviewDecision.IN_REVIEW)
        self.assertEqual(self.client.post(f'/api/review-tasks/{self.task.pk}/resubmit/').status_code, 400)

# Create your tests here.
