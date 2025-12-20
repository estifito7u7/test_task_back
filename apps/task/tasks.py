# tasks.py
from celery import shared_task
from django.utils.timezone import now
from apps.task.models import Task
from apps.task.utils import notify_task_update

@shared_task
def check_expired_tasks():
    expired = Task.objects.filter(end_date__lt=now(), active=True)
    for task in expired:
        task.active = False
        task.save(update_fields=["active"])
        notify_task_update(task)
        print(f"Tarea desactivada: {task.name}")
