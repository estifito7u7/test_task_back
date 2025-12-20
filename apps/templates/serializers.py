# serializers.py
from rest_framework import serializers
from .models import Template, TemplateRating
from django.contrib.auth import get_user_model
User  = get_user_model()
class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'photo']
class TemplateSerializer(serializers.ModelSerializer):
    columns = serializers.ListField(
        child=serializers.CharField(),
        required=False
    )
    average_rating = serializers.FloatField(read_only=True)
    user = UserSerializer(read_only=True)
    class Meta:
        model = Template
        fields = ['id', 'name', 'description', 'image', 'columns', 'user', 'published', 'average_rating']
    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user 
        return super().create(validated_data)

    def update(self, instance, validated_data):
       
        validated_data.pop('user', None)
        return super().update(instance, validated_data)

class TemplateRatingSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    template = serializers.PrimaryKeyRelatedField(queryset=Template.objects.all())

    class Meta:
        model = TemplateRating
        fields = ['id', 'template', 'user', 'rating', ]
    