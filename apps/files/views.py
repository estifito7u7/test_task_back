# views.py
from rest_framework import viewsets, permissions
from .models import File
from .serializers import UploadedFileSerializer
from apps.projects.access import accessible_projects

class FileViewSet(viewsets.ModelViewSet):

    queryset = File.objects.select_related('evidence').all()
    serializer_class = UploadedFileSerializer
    # permission_classes = [permissions.IsAuthenticated]  # ajusta a tus necesidades

    # Opcional: filtrar por evidencia con ?evidence_id=
    def get_queryset(self):
        user = self.request.user
        qs = super().get_queryset().filter(evidence__task__project__in=accessible_projects(user))
        evidence_id = self.request.query_params.get('evidence_id')
        if evidence_id:
            qs = qs.filter(evidence_id=evidence_id)
        return qs
    def perform_create(self, serializer):
        # Guarda el usuario que hace la petición en el campo 'user' automáticamente
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        # Opcionalmente, actualiza el usuario también cuando haces update
        serializer.save(user=self.request.user)
