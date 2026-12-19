from django.db.models import Q
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.projects.models import Project


def accessible_projects(user):
    if not user or not user.is_authenticated:
        return Project.objects.none()
    return Project.objects.filter(Q(in_charge=user) | Q(assign=user)).distinct()


def require_project_access(user, project):
    if not accessible_projects(user).filter(pk=project.pk).exists():
        raise PermissionDenied('No tienes acceso a este proyecto.')
    return project


def require_related_project(user, obj, field='project'):
    project = getattr(obj, field, None)
    if project is None:
        raise ValidationError({field: 'Se requiere un proyecto válido.'})
    require_project_access(user, project)
    return obj
