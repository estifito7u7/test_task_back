from django.db.models import F

from apps.task.models import Task


def reposition_task(task, new_column_id, new_position, first_column_id, last_column_id):
    """Update board ordering and status inside the caller's transaction."""
    old_column_id = task.column_id
    if old_column_id == new_column_id:
        if task.position < new_position:
            Task.objects.filter(
                column_id=new_column_id,
                position__gt=task.position,
                position__lte=new_position,
            ).update(position=F('position') - 1)
        elif task.position > new_position:
            Task.objects.filter(
                column_id=new_column_id,
                position__gte=new_position,
                position__lt=task.position,
            ).update(position=F('position') + 1)
    else:
        Task.objects.filter(column_id=old_column_id, position__gt=task.position).update(position=F('position') - 1)
        Task.objects.filter(column_id=new_column_id, position__gte=new_position).update(position=F('position') + 1)

    task.column_id = new_column_id
    task.position = new_position
    if new_column_id == first_column_id:
        task.status = Task.CREATED
    elif new_column_id == last_column_id:
        task.status = Task.COMPLETED
    else:
        task.status = Task.IN_PROGRESS
    task.save(update_fields=['column_id', 'position', 'status'])
    return task
