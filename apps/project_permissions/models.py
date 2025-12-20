from django.db import models
from django.contrib.auth.models import User
from apps.projects.models import Project 
from django.conf import settings
class ProjectPermission(models.Model):
    PERMISSION_CHOICES = [
        ('create_task', 'Create tasks'),
        ('edit_task', 'Edit tasks'),
        ('delete_task', 'Delete tasks'),

        ('create_evidences', 'Create evidences'),
        ('edit_evidences', 'Edit evidences'),
        ('delete_evidences', 'Delete evidences'),

        ('create_comments', 'Create comments'),
        ('edit_comments', 'Edit comments'),
        ('delete_comments', 'Delete comments'),

        ('view_information_project', 'View project information'),
        ('view_review_project', 'View project review'),

        ('manage_users', 'Manage users'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='project_permissions')
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='permissions')
    permission = models.CharField(max_length=40, choices=PERMISSION_CHOICES)

    class Meta:
        unique_together = ('user', 'project', 'permission')
        verbose_name = "Project Permission"
        verbose_name_plural = "Project Permissions"

    def __str__(self):
        return f"{self.user.username} - {self.get_permission_display()} - {self.project.name}"
