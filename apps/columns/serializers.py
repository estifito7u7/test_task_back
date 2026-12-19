from rest_framework import serializers
from apps.columns.models import Column
from apps.projects.access import require_project_access
from apps.task.serializers import TaskReadSerializer  # Importa TaskSerializer

class ColumnSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        project = attrs.get('project', getattr(self.instance, 'project', None))
        if project is None:
            raise serializers.ValidationError({'project': 'Se requiere un proyecto.'})
        require_project_access(self.context['request'].user, project)
        return attrs
    tasks = serializers.SerializerMethodField()  # Asegura que las tareas vengan ordenadas

    class Meta:
        model = Column
        fields = '__all__'

    def get_tasks(self, obj):
        """ Devuelve las tareas ordenadas por posición. """
        tasks = obj.tasks.all().order_by('position')  # Ordena por position antes de serializar
        return TaskReadSerializer(tasks, many=True).data
