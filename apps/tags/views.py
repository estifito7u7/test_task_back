from rest_framework import viewsets
from .models import Tag
from .serializers import TagSerializer
from apps.projects.access import accessible_projects


class TagViewSet(viewsets.ModelViewSet):
    queryset = Tag.objects.all() 
    serializer_class = TagSerializer

    def get_queryset(self):
        project_id = self.request.query_params.get('project')
        queryset = super().get_queryset().filter(project__in=accessible_projects(self.request.user))
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        return queryset
