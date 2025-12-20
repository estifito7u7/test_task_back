from rest_framework import serializers
from apps.task.models import Task
from apps.files.models import File
from django.conf import settings
import os

from apps.reviewTask.models import ReviewTaskHistory

class TaskWithFilesSerializer(serializers.ModelSerializer):
    files = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            'id', 'name', 'description', 'is_evidence',
            'priority', 'status', 'start_date', 'end_date',
            'files', 'project'
        ]

    def get_files(self, obj):
        files = File.objects.filter(evidence__task=obj)
        result = []
        for file in files:
            result.append({
                'id': file.id,
                'file': f"{settings.SITE_DOMAIN}{file.file.url}", 
                'extension': os.path.splitext(file.file.name)[1].lower(),
                'user': {
                    'id': file.user.id if file.user else None,
                    'first_name': file.user.first_name if file.user else '',
                    'last_name': file.user.last_name if file.user else '',
                    'photo': f"{settings.SITE_DOMAIN}/media/{file.user.photo}" if file.user and file.user.photo else None,

            }
            })
        return result


from rest_framework import serializers

class ReviewTaskUpdateSerializer(serializers.Serializer):
    project_id = serializers.IntegerField()
    good_task_ids = serializers.ListField(child=serializers.IntegerField(), required=False)
    bad_task_ids = serializers.ListField(child=serializers.IntegerField(), required=False)



# serializers.py

class ReviewTaskHistorySerializer(serializers.ModelSerializer):
    good_tasks = TaskWithFilesSerializer(many=True)
    bad_tasks = TaskWithFilesSerializer(many=True)

    class Meta:
        model = ReviewTaskHistory
        fields = ["id", "name", "created_at", "good_tasks", "bad_tasks"]
