# notifications/models.py
from django.db import models
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.auth import get_user_model

User = get_user_model()

class Notification(models.Model):
    NOTIFICATION_TYPES = (
        ('info', 'Info'),
        ('success', 'Éxito'),
        ('warning', 'Advertencia'),
        ('error', 'Error'),
        ('member_joined', 'Miembro se unió'),
        ('member_removed', 'Miembro removido'),
        ('group_invitation', 'Invitación a grupo'),
        ('group_renamed', 'Grupo renombrado'),
        ('invitation_rejected', 'Invitación rechazada'),
        ('task_assigned', 'Tarea asignada'),
        ('task_approved', 'Tarea aprobada'),
        ('task_changes_requested', 'Cambios solicitados'),
        ('task_resubmitted', 'Tarea reenviada'),
        ('project_assigned', 'Proyecto asignado'),
        ('project_comment', 'Comentario de proyecto'),
        ('comment_reply', 'Respuesta a comentario'),
        ('project_member_joined', 'Miembro se unió al proyecto'),
        ('project_invite', 'Invitación a proyecto'),
    )

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, related_name='sent_notifications', null=True, blank=True)
    verb = models.CharField(max_length=255)  # ej: "se unió al grupo"
    type = models.CharField(max_length=30, choices=NOTIFICATION_TYPES, default='info')
    unread = models.BooleanField(default=True)
    data = models.JSONField(default=dict, blank=True)
    # Stable, caller-supplied identity for retry-safe domain events. Null keeps
    # backwards-compatible behaviour for one-off notifications.
    event_key = models.CharField(max_length=255, null=True, blank=True)
    
    # Para relacionar con cualquier modelo (opcional)
    target_content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, null=True, blank=True)
    target_object_id = models.PositiveIntegerField(null=True, blank=True)
    target = GenericForeignKey('target_content_type', 'target_object_id')

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', '-created_at']),
            models.Index(fields=['recipient', 'unread', '-created_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['recipient', 'event_key'],
                condition=models.Q(event_key__isnull=False),
                name='uniq_notification_recipient_event',
            ),
        ]

    def __str__(self):
        return f"{self.actor} {self.verb} → {self.recipient}"

    def mark_as_read(self):
        if self.unread:
            self.unread = False
            self.save(update_fields=['unread'])
