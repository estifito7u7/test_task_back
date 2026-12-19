
from django.db import models

from apps.task.models import Task
from apps.projects.models import Project
from django.utils import timezone
# Create your models here.
class ReviewTask(models.Model):
   tasks =models.ManyToManyField(Task, related_name='tasks', blank=True)
   project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='review_tasks',
        null=False, 
    )
   good_tasks = models.ManyToManyField(Task, related_name='review_good_tasks', blank=True)
   bad_tasks = models.ManyToManyField(Task, related_name='review_bad_tasks', blank=True)


class ReviewTaskHistory(models.Model):
    review_task = models.ForeignKey(ReviewTask, on_delete=models.CASCADE, related_name='history')
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(null=True, blank=True, default=timezone.now)
    good_tasks = models.ManyToManyField(Task, related_name='history_good_tasks')
    bad_tasks = models.ManyToManyField(Task, related_name='history_bad_tasks')

    def __str__(self):
        return f"{self.name} - {self.created_at}"


class TaskReviewDecision(models.Model):
    IN_REVIEW = 'in_review'
    CHANGES_REQUESTED = 'changes_requested'
    APPROVED = 'approved'
    STATUS_CHOICES = [
        (IN_REVIEW, 'En revisión'),
        (CHANGES_REQUESTED, 'Requiere cambios'),
        (APPROVED, 'Aprobado'),
    ]

    task = models.OneToOneField(Task, on_delete=models.CASCADE, related_name='review_decision')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=IN_REVIEW)
    reason = models.TextField(blank=True)
    reviewer = models.ForeignKey('user.UserAccount', on_delete=models.SET_NULL, null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=['status', 'reviewed_at'])]
