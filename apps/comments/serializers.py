# serializers.py - SIMPLE Y FUNCIONANDO
from rest_framework import serializers
from .models import Comment, Reaction, Evidence
from apps.projects.access import require_project_access
from django.contrib.auth import get_user_model
from core.images import optimize_image_upload

User = get_user_model()

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'photo']

class CommentSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        evidence = attrs.get('evidence', getattr(self.instance, 'evidence', None))
        if evidence is None or evidence.task_id is None:
            raise serializers.ValidationError({'evidence_id': 'Se requiere una evidencia de proyecto.'})
        require_project_access(self.context['request'].user, evidence.task.project)
        parent = attrs.get('parent')
        if parent and parent.evidence_id != evidence.pk:
            raise serializers.ValidationError({'parent_id': 'La respuesta debe pertenecer a la misma evidencia.'})
        text = attrs.get('text', getattr(self.instance, 'text', ''))
        image = attrs.get('image', getattr(self.instance, 'image', None))
        if not str(text or '').strip() and not image:
            raise serializers.ValidationError({'non_field_errors': ['Envía texto o una imagen.']})
        return attrs
    evidence_id = serializers.PrimaryKeyRelatedField(
        queryset=Evidence.objects.all(), 
        source='evidence', 
        write_only=True
    )
    
    parent_id = serializers.PrimaryKeyRelatedField(
        queryset=Comment.objects.all(), 
        source='parent', 
        required=False, 
        allow_null=True
    )
    
    user = UserSerializer(read_only=True)
    replies_count = serializers.SerializerMethodField()
    likes_count = serializers.SerializerMethodField()
    dislikes_count = serializers.SerializerMethodField()
    user_reaction = serializers.SerializerMethodField()
    image = serializers.ImageField(write_only=True, required=False, allow_null=False)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            'id', 'evidence_id', 'text', 'parent_id', 'image', 'image_url',
            'created_at', 'updated_at', 'user',
            'replies_count', 'likes_count', 'dislikes_count', 'user_reaction'
        ]
        read_only_fields = ['id', 'user', 'created_at', 'updated_at']
        extra_kwargs = {'text': {'required': False, 'allow_blank': True}}

    def validate_image(self, image):
        return optimize_image_upload(image)

    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)

    def get_replies_count(self, obj):
        return obj.replies.count()

    def get_likes_count(self, obj):
        return obj.reactions.filter(type='like').count()

    def get_dislikes_count(self, obj):
        return obj.reactions.filter(type='dislike').count()

    def get_user_reaction(self, obj):
        user = self.context['request'].user
        reaction = obj.reactions.filter(user=user).first()
        return {'type': reaction.type} if reaction else None

    def get_image_url(self, obj):
        if not obj.image:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(obj.image.url) if request else obj.image.url

class ReactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reaction
        fields = ['id', 'user', 'comment', 'type']
