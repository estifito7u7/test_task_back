from rest_framework import viewsets
from .models import Evidence
from .serializers import EvidenceSerializer
from apps.projects.access import accessible_projects
from django.db.models import Count

class EvidenceViewSet(viewsets.ModelViewSet):
    queryset = Evidence.objects.all() 
    serializer_class = EvidenceSerializer

    def get_queryset(self):
        task_id = self.request.query_params.get("task_id")
        queryset = super().get_queryset().filter(
            task__project__in=accessible_projects(self.request.user)
        ).annotate(comments_count=Count('comments', distinct=True))
        if task_id is not None:
            queryset = queryset.filter(task_id=task_id)
        return queryset.order_by('id')
