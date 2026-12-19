from rest_framework import viewsets, permissions, status
from rest_framework.response import Response
from rest_framework.decorators import action
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.shortcuts import get_object_or_404
from .models import Comment, Reaction, Evidence
from .serializers import CommentSerializer, ReactionSerializer

class CommentViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = CommentSerializer

    def get_queryset(self):
        """Obtiene comentarios optimizados con filtros"""
        from apps.projects.access import accessible_projects
        queryset = Comment.objects.filter(evidence__task__project__in=accessible_projects(self.request.user)).select_related('user', 'evidence', 'parent__user') \
            .prefetch_related('replies__user', 'reactions__user')

        evidence_id = self.request.query_params.get('evidence_id')
        parent_id = self.request.query_params.get('parent_id')
        
        if evidence_id:
            queryset = queryset.filter(evidence_id=evidence_id)
            if parent_id:
                queryset = queryset.filter(parent_id=parent_id)
            else:
                queryset = queryset.filter(parent__isnull=True)
                
        return queryset.order_by('created_at')

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def perform_create(self, serializer):
        comment = serializer.save()
        from apps.notifications.events import notify_comment
        notify_comment(comment)
        ws_serializer = CommentSerializer(comment, context={'request': self.request})
        
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f"evidence_{comment.evidence.id}",
            {
                "type": "comment_event",
                "action": "created",
                "comment": ws_serializer.data,
            },
        )

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    def update(self, request, *args, **kwargs):
        return self.partial_update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(serializer.data)

    def perform_update(self, serializer):
        comment = serializer.save()
        
        ws_serializer = CommentSerializer(comment, context={'request': self.request})
        
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f"evidence_{comment.evidence.id}",
            {
                "type": "comment_event",
                "action": "updated",
                "comment": ws_serializer.data,
            },
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def perform_destroy(self, instance):
   
        evidence_id = instance.evidence.id
        comment_id = instance.id
        
        def delete_tree(comment):
            for reply in comment.replies.all():
                delete_tree(reply)
            comment.reactions.all().delete()
            comment.delete()
        
        delete_tree(instance)
        
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f"evidence_{evidence_id}",
            {
                "type": "comment_event",
                "action": "deleted",
                "comment_id": comment_id,
            },
        )

    @action(detail=True, methods=['get'])
    def replies(self, request, pk=None):
        comment = self.get_object()
        queryset = comment.replies.select_related('user').prefetch_related('reactions__user')
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class ReactionViewSet(viewsets.ModelViewSet):
    queryset = Reaction.objects.select_related('user', 'comment__evidence', 'comment__user').all()
    serializer_class = ReactionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        from apps.projects.access import accessible_projects
        return super().get_queryset().filter(
            user=self.request.user,
            comment__evidence__task__project__in=accessible_projects(self.request.user),
        )

    def create(self, request, *args, **kwargs):
        """Crea, elimina o cambia la reacción de un usuario a un comentario."""
        user = request.user
        comment_id = request.data.get("comment")
        reaction_type = request.data.get("type")

        if not comment_id or not reaction_type:
            return Response({"detail": "Faltan comment y type"}, status=400)

        try:
            from apps.projects.access import accessible_projects
            comment = Comment.objects.get(pk=comment_id, evidence__task__project__in=accessible_projects(user))
        except Comment.DoesNotExist:
            return Response({"detail": "Comentario no encontrado"}, status=404)

        if comment.user == user:
            return Response({"detail": "No puedes reaccionar a tus comentarios"}, status=400)

        existing_reaction = Reaction.objects.filter(user=user, comment=comment).first()

        channel_layer = get_channel_layer()
        reaction_data = {"user_id": user.id, "comment_id": comment.id, "type": reaction_type}

        if existing_reaction:
            if existing_reaction.type == reaction_type:
                existing_reaction.delete()
                action = "removed"
            else:
                existing_reaction.delete()
                Reaction.objects.create(user=user, comment=comment, type=reaction_type)
                action = "updated"
        else:
            Reaction.objects.create(user=user, comment=comment, type=reaction_type)
            action = "created"

        async_to_sync(channel_layer.group_send)(
            f"evidence_{comment.evidence.id}",
            {
                "type": "reaction_event",
                "action": action,
                "reaction": reaction_data,
            },
        )

        likes_count = comment.reactions.filter(type='like').count()
        dislikes_count = comment.reactions.filter(type='dislike').count()

        return Response({
            "status": action,
            "likes_count": likes_count,
            "dislikes_count": dislikes_count,
        }, status=200)
   
    @action(detail=False, methods=['get'])
    def summary(self, request):
        comment_id = request.query_params.get('comment_id')
        if not comment_id:
            return Response({"detail": "Se requiere comment_id"}, status=400)
            
        comment = get_object_or_404(Comment, pk=comment_id)
        return Response({
            'comment_id': comment_id,
            'likes_count': comment.reactions.filter(type='like').count(),
            'dislikes_count': comment.reactions.filter(type='dislike').count(),
        })
