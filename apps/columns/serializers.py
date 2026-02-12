from rest_framework import serializers
from apps.columns.models import Column
from apps.task.serializers import TaskReadSerializer  # Importa TaskSerializer

class ColumnSerializer(serializers.ModelSerializer):
    tasks = serializers.SerializerMethodField()  # Asegura que las tareas vengan ordenadas

    class Meta:
        model = Column
        fields = '__all__'

    def get_tasks(self, obj):
        """ Devuelve las tareas ordenadas por posición. """
        tasks = obj.tasks.all().order_by('position')  # Ordena por position antes de serializar
        return TaskReadSerializer(tasks, many=True).data
