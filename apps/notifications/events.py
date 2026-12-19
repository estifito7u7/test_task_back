from django.contrib.auth import get_user_model

from .utils import get_user_display_name, send_notification


def notify_project_assignments(project, actor, previous_ids=()):
    current = set(project.assign.values_list('id', flat=True))
    if project.in_charge_id:
        current.add(project.in_charge_id)
    new_ids = current - set(previous_ids) - {actor.pk}
    version = project.updated_at.isoformat() if project.updated_at else str(project.pk)
    for user in get_user_model().objects.filter(pk__in=new_ids, is_active=True):
        send_notification(user, actor, f'{get_user_display_name(actor)} te asignó al proyecto "{project.name}"',
                          'project_assigned', project, {'url': f'/projects/{project.pk}', 'project_id': project.pk},
                          event_key=f'project-assigned:{project.pk}:{version}')


def notify_task_assignments(task, actor, previous_ids=()):
    current = set(task.assign.values_list('id', flat=True))
    if task.in_charge_id:
        current.add(task.in_charge_id)
    members = set(task.project.assign.values_list('id', flat=True))
    if task.project.in_charge_id:
        members.add(task.project.in_charge_id)
    new_ids = (current & members) - set(previous_ids) - {actor.pk}
    change_id = task.changes.order_by('-pk').values_list('pk', flat=True).first()
    version = change_id or task.date_created.isoformat()
    for user in get_user_model().objects.filter(pk__in=new_ids, is_active=True):
        send_notification(user, actor, f'{get_user_display_name(actor)} te asignó la tarea "{task.name}"',
                          'task_assigned', task, {'url': f'/projects/{task.project_id}', 'project_id': task.project_id, 'task_id': task.pk},
                          event_key=f'task-assigned:{task.pk}:{version}')


def notify_comment(comment):
    project = comment.evidence.task.project
    member_ids = set(project.assign.values_list('id', flat=True))
    if project.in_charge_id:
        member_ids.add(project.in_charge_id)
    if comment.parent_id:
        # A reply is personal: do not fan it out as a new project comment.
        recipient_ids = {comment.parent.user_id} & member_ids
    else:
        recipient_ids = member_ids
    recipient_ids.discard(comment.user_id)
    kind = 'comment_reply' if comment.parent_id else 'project_comment'
    verb = (f'{get_user_display_name(comment.user)} respondió a tu comentario' if comment.parent_id else
            f'{get_user_display_name(comment.user)} comentó en "{project.name}"')
    for user in get_user_model().objects.filter(pk__in=recipient_ids, is_active=True):
        send_notification(user, comment.user, verb, kind, comment,
                          {'url': f'/projects/{project.pk}', 'project_id': project.pk,
                           'task_id': comment.evidence.task_id, 'evidence_id': comment.evidence_id,
                           'comment_id': comment.pk, 'message': comment.text[:180]},
                          event_key=f'comment:{comment.pk}')
