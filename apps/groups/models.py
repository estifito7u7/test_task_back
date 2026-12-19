# groups/models.py
from django.db import models
from django.contrib.auth import get_user_model
import random
import string

from apps.user.models import UserAccount

User = get_user_model()

def generate_group_code():
    prefix = "GRP-"
    code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"{prefix}{code}"

class Group(models.Model):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=12, unique=True, default=generate_group_code, editable=False)
    members = models.ManyToManyField(
        User,
        related_name='team_groups',  
        blank=True
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_groups')

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Grupo"
        verbose_name_plural = "Grupos"

    def __str__(self):
        return f"{self.name} ({self.code})"

    def member_count(self):
        return self.members.count()
    member_count.short_description = "Miembros"


class GroupInvitation(models.Model):
    group = models.ForeignKey(Group, on_delete=models.CASCADE)
    invited_user = models.ForeignKey(UserAccount, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    accepted = models.BooleanField(null=True)  # None=pendiente, True=aceptó, False=rechazó

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['group', 'invited_user'],
                name='uniq_group_invitation_recipient',
            ),
        ]
