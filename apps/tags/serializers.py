from rest_framework import serializers
from .models import Tag
from apps.projects.access import require_project_access

class TagSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        if self.parent is not None and getattr(self.parent, 'parent', None).__class__.__name__ == 'ProjectSerializer':
            return attrs
        project = attrs.get('project', getattr(self.instance, 'project', None))
        if project is None:
            raise serializers.ValidationError({'project': 'Se requiere un proyecto.'})
        require_project_access(self.context['request'].user, project)
        return attrs
    class Meta:
        model = Tag
        fields = ['id', 'name', 'color' , 'project']


    def validate_color(self, value):
        if not value.startswith('#') or len(value) not in [4, 7]:
            raise serializers.ValidationError("El color debe estar en formato HEX, como #ff5733.")
        return value

