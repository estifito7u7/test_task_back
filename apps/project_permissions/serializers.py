# project_permissions/serializers.py
from rest_framework import serializers
from .models import ProjectPermission

class ProjectPermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectPermission
        fields = ['user' , 'permission']

class ProjectPermissionInputSerializer(serializers.Serializer):
    user = serializers.IntegerField()
    permissions = serializers.ListField(
        child=serializers.ChoiceField(choices=[
            'create_task',
            'edit_task',
            'delete_task',
            'create_evidences',
            'edit_evidences',
            'delete_evidences',
            'create_comments',
            'manage_users',
            'view_information_project',
            'view_review_project',
        ])
    )
