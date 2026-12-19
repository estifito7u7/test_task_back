from django.db import models
from django.contrib.auth import get_user_model
from apps.evidences.models import Evidence
import os

User = get_user_model()


def comment_image_upload_path(instance, filename):
    owner = instance.user.email if instance.user_id and instance.user.email else 'anonymous'
    return os.path.join(owner, 'comments', str(instance.evidence_id), filename)

class Comment(models.Model):
    evidence = models.ForeignKey(Evidence, on_delete=models.CASCADE, related_name='comments')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comments')
    text = models.TextField(blank=True)
    image = models.ImageField(upload_to=comment_image_upload_path, null=True, blank=True)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='replies')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"Comment by {self.user} on {self.evidence}"

class Reaction(models.Model):
    LIKE = 'like'
    DISLIKE = 'dislike'
    REACTION_CHOICES = [
        (LIKE, 'Like'),
        (DISLIKE, 'Dislike'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reactions')
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name='reactions')
    type = models.CharField(max_length=10, choices=REACTION_CHOICES)

    class Meta:
        unique_together = ('user', 'comment') 

    def __str__(self):
        return f"{self.type} by {self.user} on Comment {self.comment.id}"
