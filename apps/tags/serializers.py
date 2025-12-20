from rest_framework import serializers
from .models import Tag

class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'name', 'color' , 'project']
        

    def validate_color(self, value):
        if not value.startswith('#') or len(value) not in [4, 7]:
            raise serializers.ValidationError("El color debe estar en formato HEX, como #ff5733.")
        return value
    