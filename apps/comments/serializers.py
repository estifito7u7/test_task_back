# serializers.py - SIMPLE Y FUNCIONANDO
from rest_framework import serializers
from .models import Comment, Reaction, Evidence
from django.contrib.auth import get_user_model

User = get_user_model()

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'photo']

class CommentSerializer(serializers.ModelSerializer):
    evidence_id = serializers.PrimaryKeyRelatedField(
        queryset=Evidence.objects.all(), 
        source='evidence', 
        write_only=True
    )
    
    # 🔥 FIX: QUITAR write_only=True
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

    class Meta:
        model = Comment
        fields = [
            'id', 'evidence_id', 'text', 'parent_id',
            'created_at', 'updated_at', 'user',
            'replies_count', 'likes_count', 'dislikes_count', 'user_reaction'
        ]
        read_only_fields = ['id', 'user', 'created_at', 'updated_at']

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

class ReactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reaction
        fields = ['id', 'user', 'comment', 'type']