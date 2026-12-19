from django.http import FileResponse, Http404
from django.core.files.storage import default_storage
from django.db.models import Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from apps.files.models import File
from apps.projects.access import accessible_projects
from apps.projects.models import Project, ArchivedFile, ArchivedProject
from apps.templates.models import Template
from apps.user.models import UserAccount
from apps.comments.models import Comment


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def protected_media(request, path):
    projects = accessible_projects(request.user)
    document = File.objects.filter(
        file=path, evidence__task__project__in=projects
    ).first()
    if document:
        field = document.file
    else:
        comment = Comment.objects.filter(
            image=path, evidence__task__project__in=projects
        ).first()
        archived = ArchivedProject.objects.filter(Q(in_charge=request.user) | Q(assign=request.user)).distinct()
        archived_document = ArchivedFile.objects.filter(
            file=path, archived_evidence__archived_task__archived_project__in=archived
        ).first()
        project = Project.objects.filter(photo=path, pk__in=projects).first()
        if comment:
            field = comment.image
        elif project:
            field = project.photo
        elif archived_document:
            field = archived_document.file
        elif archived.filter(photo=path).exists():
            field = path
        else:
            template = Template.objects.filter(image=path).first()
            if template and (template.published or template.user_id == request.user.pk or
                             (template.user_id is None and Project.objects.filter(
                                 pk__in=projects, template=template
                             ).exists())):
                field = template.image
            else:
                user = UserAccount.objects.filter(photo=path).first()
                if user and (user.pk == request.user.pk or Project.objects.filter(
                    pk__in=projects, assign=user
                ).exists()):
                    field = user.photo
                else:
                    raise Http404
    try:
        response = FileResponse(default_storage.open(field, 'rb') if isinstance(field, str) else field.open('rb'))
    except (OSError, ValueError):
        raise Http404
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
