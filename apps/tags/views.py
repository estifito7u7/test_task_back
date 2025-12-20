from rest_framework import viewsets
from .models import Tag
from .serializers import TagSerializer


class TagViewSet(viewsets.ModelViewSet):
    queryset = Tag.objects.all() 
    serializer_class = TagSerializer

    def get_queryset(self):
        project_id = self.request.query_params.get('project')
        if project_id:
            return Tag.objects.filter(project_id=project_id)
        return Tag.objects.all()
