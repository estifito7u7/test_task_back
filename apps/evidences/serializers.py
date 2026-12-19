from rest_framework import serializers
from .models import Evidence
from apps.projects.access import require_project_access

class EvidenceSerializer(serializers.ModelSerializer):
    comments_count = serializers.IntegerField(read_only=True)

    def validate(self, attrs):
        task = attrs.get('task', getattr(self.instance, 'task', None))
        if task is None:
            raise serializers.ValidationError({'task': 'Se requiere una tarea.'})
        require_project_access(self.context['request'].user, task.project)
        return attrs

    class Meta:
        model = Evidence
        fields = '__all__'
