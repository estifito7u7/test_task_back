from rest_framework import viewsets
from .models import Evidence
from .serializers import EvidenceSerializer

class EvidenceViewSet(viewsets.ModelViewSet):
    queryset = Evidence.objects.all() 
    serializer_class = EvidenceSerializer

    def get_queryset(self):
        task_id = self.request.query_params.get("task_id")
        if task_id is not None:
            return Evidence.objects.filter(task_id=task_id)
        return super().get_queryset()
