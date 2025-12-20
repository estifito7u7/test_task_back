from django.db import models
from apps.projects.models import Project


class Column(models.Model):
  
    name = models.CharField(max_length=255)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='columns',
        null=False, 
    )
    def __str__(self):
        return self.name