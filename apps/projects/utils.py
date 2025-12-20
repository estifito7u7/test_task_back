from datetime import timezone
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from django.utils.crypto import get_random_string
from django.db import transaction
from apps.projects.models import (
    ArchivedProjectPermission, ArchivedReviewTask, ArchivedReviewTaskHistory, ArchivedTag, Project, ArchivedProject, ArchivedColumn, ArchivedTask,
    ArchivedEvidence, ArchivedComment, ArchivedReaction, ArchivedFile
)
from apps.task.models import Task
from apps.columns.models import Column
from apps.evidences.models import Evidence
from apps.comments.models import Comment, Reaction
from apps.files.models import File
from apps.projects.serializers import ProjectSerializer
from apps.tags.models import Tag
from apps.project_permissions.models import ProjectPermission
from apps.reviewTask.models import ReviewTask, ReviewTaskHistory
from apps.files.signals import delete_evidence_folder
from django.db.models.signals import post_delete

from apps.evidences.signals import delete_file_from_storage

def notify_assigned_users(project):
    channel_layer = get_channel_layer()
    
    user_ids = list(project.assign.values_list("id", flat=True))  # usuarios asignados
    user_ids.append(project.in_charge.id)  # incluir encargado

    for user_id in set(user_ids):
        async_to_sync(channel_layer.group_send)(
            f"user_{user_id}",  # 🔔 enviar a cada usuario
            {
                "type": "send_project_reload",
                "data": {
                    "type": "project_reload",
                    "project_id": project.id,
                    "message": "Proyecto actualizado",
                }
            }
        )


def notify_invitation_users(invite_code: str, project_id: int | None = None, user: dict | None = None):
    channel_layer = get_channel_layer()
    data = {
        "type": "invitation_update",
        "project_id": project_id,
        "message": "Se ha actualizado la invitación.",
    }
    if user:
        data["user"] = user

    async_to_sync(channel_layer.group_send)(
        f"invite_{invite_code}",
        {
            "type": "send_invitation_update", 
            "data": data
        }
    )


def generate_unique_code(length=8):
    while True:
        code = get_random_string(length).upper()
        if not Project.objects.filter(code=code).exists() and not ArchivedProject.objects.filter(code=code).exists():
            return code

# otros imports omitidos para claridad

@transaction.atomic
def archive_project(project: Project) -> ArchivedProject:
    # 🔌 Desconectar el signal que borra carpetas
    post_delete.disconnect(delete_evidence_folder, sender=Evidence)
    post_delete.disconnect(delete_file_from_storage, sender=File)

    try:
        archived_project = ArchivedProject.objects.create(
            original_id=project.id,
            code=project.code,
            name=project.name,
            description=project.description,
            in_charge=project.in_charge,
            priority=project.priority,
            date_created=project.date_created,
            photo=project.photo,
            template=project.template,
            start_date=project.start_date,  
            end_date=project.end_date,    
        )
        archived_project.assign.set(project.assign.all())

        # Archivar permisos
        permissions = ProjectPermission.objects.filter(project=project)
        for perm in permissions:
            ArchivedProjectPermission.objects.create(
                archived_project=archived_project,
                user=perm.user,
                permission=perm.permission,
            )

        # Archivar tags
        for tag in project.tags.all():
            ArchivedTag.objects.create(
                archived_project=archived_project,
                original_id=tag.id,
                name=tag.name,
                color=tag.color,
            )

        # Diccionario de tareas
        original_to_archived_task = {}

        # Archivar columnas y tareas
        for column in project.columns.all():
            archived_column = ArchivedColumn.objects.create(
                archived_project=archived_project,
                name=column.name,
            )
            for task in column.tasks.all():
                archived_task = ArchivedTask.objects.create(
                    archived_column=archived_column,
                    archived_project=archived_project,
                    name=task.name,
                    description=task.description,
                    priority=task.priority,
                    status=task.status,
                    end_date=task.end_date,
                    start_date=task.start_date,
                    content=task.content,
                    position=task.position,
                    is_evidence=task.is_evidence,
                    date_created=task.date_created,
                    in_charge=task.in_charge,
                   
                )
                archived_task.assign.set(task.assign.all())
                archived_task.tags.set(task.tags.all())

                archived_tags_for_task = ArchivedTag.objects.filter(
                    archived_project=archived_project,
                    original_id__in=task.tags.values_list('id', flat=True)
                )
                archived_task.original_tags.set(archived_tags_for_task)

                original_to_archived_task[task.id] = archived_task

                # Archivar evidencias
                for evidence in task.evidences.all():
                    archived_evidence = ArchivedEvidence.objects.create(
                        archived_task=archived_task,
                        comment=evidence.comment,
                        is_files=evidence.is_files,
                    )

                    for file in evidence.files.all():
                        ArchivedFile.objects.create(
                            archived_evidence=archived_evidence,
                            file=file.file,
                        )

                    old_to_new_comments = {}
                    for comment in evidence.comments.all():
                        archived_comment = ArchivedComment.objects.create(
                            archived_evidence=archived_evidence,
                            user=comment.user,
                            text=comment.text,
                            parent=None,
                            created_at=comment.created_at,
                            updated_at=comment.updated_at,
                        )
                        old_to_new_comments[comment.id] = archived_comment

                    for comment in evidence.comments.all():
                        if comment.parent_id:
                            archived_comment = old_to_new_comments.get(comment.id)
                            archived_comment.parent = old_to_new_comments.get(comment.parent_id)
                            archived_comment.save()

                    for comment in evidence.comments.all():
                        archived_comment = old_to_new_comments.get(comment.id)
                        for reaction in comment.reactions.all():
                            ArchivedReaction.objects.create(
                                user=reaction.user,
                                archived_comment=archived_comment,
                                type=reaction.type,
                            )

        # Archivar review tasks
        for review_task in project.review_tasks.all():
            archived_review = ArchivedReviewTask.objects.create(
                archived_project=archived_project
            )
            archived_review.tasks.set([
                original_to_archived_task[t.id]
                for t in review_task.tasks.all()
                if t.id in original_to_archived_task
            ])
            archived_review.good_tasks.set([
                original_to_archived_task[t.id]
                for t in review_task.good_tasks.all()
                if t.id in original_to_archived_task
            ])
            archived_review.bad_tasks.set([
                original_to_archived_task[t.id]
                for t in review_task.bad_tasks.all()
                if t.id in original_to_archived_task
            ])

            for history in review_task.history.all():
                archived_history = ArchivedReviewTaskHistory.objects.create(
                    archived_review_task=archived_review,
                    name=history.name,
                    created_at=history.created_at or timezone.now(),
                )
                archived_history.good_tasks.set([
                    original_to_archived_task[t.id]
                    for t in history.good_tasks.all()
                    if t.id in original_to_archived_task
                ])
                archived_history.bad_tasks.set([
                    original_to_archived_task[t.id]
                    for t in history.bad_tasks.all()
                    if t.id in original_to_archived_task
                ])

        # 🔥 Eliminar el proyecto original (sin borrar carpetas gracias al disconnect)
        project.delete()

        return archived_project

    finally:
        # ✅ Reconectar el signal después del archivado
        post_delete.connect(delete_evidence_folder, sender=Evidence)
        post_delete.connect(delete_file_from_storage, sender=File)



@transaction.atomic
def restore_project(archived_project: ArchivedProject, new_code: str = None) -> Project:
    if not new_code:
        new_code = generate_unique_code()

    if Project.objects.filter(code=new_code).exists():
        raise ValueError("Ya existe un proyecto con este código.")

    # ✅ Restaurar el proyecto base
    project = Project.objects.create(
        code=new_code,
        name=archived_project.name,
        description=archived_project.description,
        in_charge=archived_project.in_charge,
        priority=archived_project.priority,
        date_created=archived_project.date_created,
        photo=archived_project.photo,
        template=archived_project.template,
        start_date=archived_project.start_date, 
        end_date=archived_project.end_date,   
    )
    project.assign.set(archived_project.assign.all())

    # ✅ Restaurar tags
    project_tags = {}
    for archived_tag in archived_project.archived_tags.all():
        tag, _ = Tag.objects.get_or_create(
            project=project,
            name=archived_tag.name,
            color=archived_tag.color,
        )
        project_tags[(tag.name, tag.color)] = tag
        project.tags.add(tag)

    # ✅ Restaurar columnas y tareas
    archived_to_restored_tasks = {}
    for archived_column in archived_project.archived_columns.all():
        column = Column.objects.create(
            project=project,
            name=archived_column.name,
        )
        for archived_task in archived_column.archived_tasks.all():
            task = Task.objects.create(
                column=column,
                project=project,
                name=archived_task.name,
                description=archived_task.description,
                priority=archived_task.priority,
                status=archived_task.status,
                end_date=archived_task.end_date,
                start_date=archived_task.start_date,
                content=archived_task.content,
                position=archived_task.position,
                is_evidence=archived_task.is_evidence,
                date_created=archived_task.date_created,
                in_charge=archived_task.in_charge,
                 
            )
            task.assign.set(archived_task.assign.all())

            # ✅ Restaurar tags originales
            restored_tags = []
            for archived_tag in archived_task.original_tags.all():
                key = (archived_tag.name, archived_tag.color)
                tag_instance = project_tags.get(key)
                if tag_instance:
                    restored_tags.append(tag_instance)
            task.tags.set(restored_tags)

            archived_to_restored_tasks[archived_task.id] = task

            # ✅ Restaurar evidencias y archivos
            old_to_new_comments = {}
            for archived_evidence in archived_task.archived_evidences.all():
                evidence = Evidence.objects.create(
                    task=task,
                    comment=archived_evidence.comment,
                    is_files=archived_evidence.is_files,
                )

                for archived_file in archived_evidence.archived_files.all():
                    File.objects.create(
                        evidence=evidence,
                        file=archived_file.file,
                    )

                # ✅ Restaurar comentarios
                for archived_comment in archived_evidence.archived_comments.all():
                    comment = Comment.objects.create(
                        evidence=evidence,
                        user=archived_comment.user,
                        text=archived_comment.text,
                        parent=None,
                        created_at=archived_comment.created_at,
                        updated_at=archived_comment.updated_at,
                    )
                    old_to_new_comments[archived_comment.id] = comment

                # ✅ Restaurar relaciones padre
                for archived_comment in archived_evidence.archived_comments.all():
                    if archived_comment.parent_id:
                        comment = old_to_new_comments.get(archived_comment.id)
                        comment.parent = old_to_new_comments.get(archived_comment.parent_id)
                        comment.save()

                # ✅ Restaurar reacciones
                for archived_comment in archived_evidence.archived_comments.all():
                    comment = old_to_new_comments.get(archived_comment.id)
                    for archived_reaction in archived_comment.archived_reactions.all():
                        Reaction.objects.create(
                            user=archived_reaction.user,
                            comment=comment,
                            type=archived_reaction.type,
                        )

    # ✅ Restaurar permisos del proyecto original
    archived_permissions = ArchivedProjectPermission.objects.filter(archived_project=archived_project)
    for archived_review in archived_project.archived_review_tasks.all():
        new_review = ReviewTask.objects.create(project=project)

        new_review.tasks.set([
            archived_to_restored_tasks.get(t.id)
            for t in archived_review.tasks.all()
            if archived_to_restored_tasks.get(t.id)
        ])
        new_review.good_tasks.set([
            archived_to_restored_tasks.get(t.id)
            for t in archived_review.good_tasks.all()
            if archived_to_restored_tasks.get(t.id)
        ])
        new_review.bad_tasks.set([
            archived_to_restored_tasks.get(t.id)
            for t in archived_review.bad_tasks.all()
            if archived_to_restored_tasks.get(t.id)
        ])

        # ⚠️ Aquí estaba el error: related_name es 'archived_history'
        for history in archived_review.archived_history.all():
            created_at = history.created_at or timezone.now()
            restored_history = ReviewTaskHistory.objects.create(
                review_task=new_review,
                name=history.name,
                created_at=created_at,
            )
            restored_history.good_tasks.set([
                archived_to_restored_tasks.get(t.id)
                for t in history.good_tasks.all()
                if archived_to_restored_tasks.get(t.id)
            ])
            restored_history.bad_tasks.set([
                archived_to_restored_tasks.get(t.id)
                for t in history.bad_tasks.all()
                if archived_to_restored_tasks.get(t.id)
            ])


    # Eliminar proyecto archivado
    archived_project.delete()
    return project