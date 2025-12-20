from django.db import models
from apps.task.models import Task

class Evidence(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='evidences', null=True, blank=True)
    comment = models.CharField(max_length=255 )
    is_files = models.BooleanField(default=False)

    def __str__(self):
        return f"Evidence for Task {self.task.id}"
