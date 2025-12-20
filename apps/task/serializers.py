from rest_framework import serializers
from apps.task.models import Task
from apps.columns.models import Column
from django.contrib.auth import get_user_model
from rest_framework import serializers
from apps.task.models import TaskChange
from apps.projects.models import Project
from apps.tags.models import Tag
from django.utils.timezone import now
User = get_user_model()

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'photo']


class TaskSerializer(serializers.ModelSerializer):
    column_id = serializers.CharField(source='column.id', read_only=True)
    assign = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        many=True,
        required=False
    )
    tags = serializers.PrimaryKeyRelatedField(
        queryset=Tag.objects.all(),
        many=True
    )
    in_charge = UserSerializer(read_only=True)
    in_charge_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        source="in_charge",
        write_only=True
    )

    class Meta:
        model = Task
        fields = [
            'id', 'name', 'description', 'assign',
            'date_created', 'priority', 'status', 'position',
            'end_date', 'start_date', 'parent' , 'open', 'duration' , 'progress' ,'column', 'column_id', 'is_evidence',
            'tags', 'project', 'in_charge', 'in_charge_id', 'active'
        ]

    def update(self, instance, validated_data):
        many_to_many_fields = ['tags', 'assign']

        for attr, value in validated_data.items():
            if attr in many_to_many_fields:
                getattr(instance, attr).set(value)
            else:
                setattr(instance, attr, value)

        # Recalcular `active`
        if instance.end_date and instance.end_date > now():
            instance.active = True
        else:
            instance.active = False

        instance.save()
        return instance

class TaskChangeSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskChange
        fields = ['id', 'task', 'change_type', 'before_data', 'after_data', 'timestamp']
