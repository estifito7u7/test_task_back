# projects/tasks.py
from celery import shared_task
from django.utils.timezone import now

from apps.projects.utils import notify_assigned_users
from .models import Project

@shared_task
def check_expired_projects():
    expired = Project.objects.filter(end_date__lt=now(), active=True)
    for project in expired:
        project.active = False
        project.save()
        notify_assigned_users(project)  
        print(f"Proyecto desactivado: {project.name}")
