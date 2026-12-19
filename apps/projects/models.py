from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone
import os
from apps.tags.models import Tag

User = get_user_model()


def project_upload_path(instance, filename):
    if instance.in_charge and instance.in_charge.email:
        return os.path.join(instance.in_charge.email, 'projects', instance.name, filename)
    return os.path.join('anonymous', 'projects', instance.name, filename)


class Project(models.Model):
    HIGH = 'High'
    MEDIUM = 'Medium'
    LOW = 'Low'

    PRIORITY_CHOICES = [
        (HIGH, 'High'),
        (MEDIUM, 'Medium'),
        (LOW, 'Low'),
    ]

    code = models.CharField(max_length=20, unique=True, null=True, blank=True)
    name = models.CharField(max_length=255)
    description = models.CharField(max_length=255)
    in_charge = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="user"
    )
    priority = models.CharField(
        max_length=6,
        choices=PRIORITY_CHOICES,
        default=MEDIUM
    )
    active = models.BooleanField(default=True)
    assign = models.ManyToManyField(
        User,
        related_name="assigned_projects",
        blank=True
    )
    date_created = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=False)
    start_date = models.DateTimeField(null=True, blank=False)
    photo = models.FileField(upload_to=project_upload_path , null=True, blank=True)
    tags = models.ManyToManyField(Tag, related_name='projects', blank=True)
    template = models.ForeignKey(
        'templates.Template',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='projects'
    )

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.in_charge and not self.assign.filter(id=self.in_charge.id).exists():
            self.assign.add(self.in_charge)

    def __str__(self):
        return f"{self.name} ({self.code})"


# -----------------------------
# INVITACIONES A PROYECTOS
# -----------------------------
class ProjectInvitation(models.Model):
    code = models.CharField(max_length=20, db_index=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    invited_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('code', 'user')
        verbose_name = "Invitación a proyecto"
        verbose_name_plural = "Invitaciones a proyectos"

    def __str__(self):
        return f"Invitación: {self.user} al proyecto con código {self.code}"
    
class ArchivedProject(models.Model):
    original_id = models.IntegerField()
    code = models.CharField(max_length=20, null=True, blank=True)
    name = models.CharField(max_length=255)
    description = models.CharField(max_length=255)
    in_charge = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="archived_in_charge")
    priority = models.CharField(max_length=6)
    active = models.BooleanField(default=True)
    assign = models.ManyToManyField(User, related_name="archived_projects", blank=True)
    date_created = models.DateTimeField()
    updated_at = models.DateTimeField(null=True, blank=True)
    photo = models.TextField(blank=True, null=True)
    tags = models.ManyToManyField(Tag, related_name="archived_projects", blank=True)
    template = models.ForeignKey('templates.Template', on_delete=models.SET_NULL, null=True, blank=True, related_name='archived_projects')
    archived_at = models.DateTimeField(auto_now_add=True)
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)

class ArchivedColumn(models.Model):
    archived_project = models.ForeignKey(ArchivedProject, on_delete=models.CASCADE, related_name='archived_columns')
    name = models.CharField(max_length=255)


class ArchivedTag(models.Model):
    original_id = models.IntegerField(null=True, blank=True) 
    archived_project = models.ForeignKey(ArchivedProject, on_delete=models.CASCADE, related_name='archived_tags')
    name = models.CharField(max_length=50)
    color = models.CharField(max_length=7, default='#000000')

    def __str__(self):
        return f"(Archivado) {self.name} ({self.color})"


class ArchivedTask(models.Model):
    original_id = models.IntegerField(null=True, blank=True)
    archived_column = models.ForeignKey(ArchivedColumn, on_delete=models.CASCADE, related_name='archived_tasks')
    archived_project = models.ForeignKey(ArchivedProject, on_delete=models.CASCADE, related_name='archived_tasks')
    active = models.BooleanField(default=True)
    progress = models.FloatField(default=0.0)
    duration = models.PositiveIntegerField(default=1)
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='archived_subtasks'
    )
    dependencies = models.ManyToManyField(
        'self',
        symmetrical=False,
        blank=True,
        related_name='archived_dependents',
    )
    open = models.BooleanField(default=True)
    name = models.CharField(max_length=255)
    description = models.CharField(max_length=255)
    priority = models.CharField(max_length=6)
    status = models.CharField(max_length=12)
    end_date = models.DateTimeField()
    start_date = models.DateTimeField(null=True, blank=True)
    content = models.TextField(blank=True)
    position = models.PositiveIntegerField(default=0)
    is_evidence = models.BooleanField(default=False)
    date_created = models.DateTimeField(default=timezone.now)
    assign = models.ManyToManyField(User, related_name='archived_tasks', blank=True)
    tags = models.ManyToManyField(Tag, related_name='archived_tasks', blank=True)
    original_tags = models.ManyToManyField(ArchivedTag, related_name='archived_original_tags', blank=True) 
    in_charge = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="archived_tasks_in_charge"
    )

class ArchivedEvidence(models.Model):
    archived_task = models.ForeignKey(ArchivedTask, on_delete=models.CASCADE, related_name='archived_evidences')
    comment = models.CharField(max_length=255)
    is_files = models.BooleanField(default=False)

class ArchivedFile(models.Model):
    archived_evidence = models.ForeignKey(ArchivedEvidence, related_name='archived_files', on_delete=models.CASCADE)
    file = models.FileField(upload_to='archived_evidence_files/')
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='archived_files'
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

class ArchivedComment(models.Model):
    archived_evidence = models.ForeignKey(ArchivedEvidence, on_delete=models.CASCADE, related_name='archived_comments')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='archived_comments')
    text = models.TextField()
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='archived_replies')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

class ArchivedReaction(models.Model):
    LIKE = 'like'
    DISLIKE = 'dislike'
    REACTION_CHOICES = [(LIKE, 'Like'), (DISLIKE, 'Dislike')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='archived_reactions')
    archived_comment = models.ForeignKey(ArchivedComment, on_delete=models.CASCADE, related_name='archived_reactions')
    type = models.CharField(max_length=10, choices=REACTION_CHOICES)

    class Meta:
        unique_together = ('user', 'archived_comment')

class ArchivedProjectPermission(models.Model):
    archived_project = models.ForeignKey(ArchivedProject, on_delete=models.CASCADE, related_name='archived_project_permissions')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    permission = models.CharField(max_length=100)

    class Meta:
        unique_together = ('archived_project', 'user', 'permission')        

class ArchivedReviewTask(models.Model):
    archived_project = models.ForeignKey(ArchivedProject, on_delete=models.CASCADE, related_name='archived_review_tasks')
    tasks = models.ManyToManyField(ArchivedTask, related_name='archived_review_tasks', blank=True)
    good_tasks = models.ManyToManyField(ArchivedTask, related_name='archived_review_good_tasks', blank=True)
    bad_tasks = models.ManyToManyField(ArchivedTask, related_name='archived_review_bad_tasks', blank=True)

class ArchivedReviewTaskHistory(models.Model):
    archived_review_task = models.ForeignKey(ArchivedReviewTask, on_delete=models.CASCADE, related_name='archived_history')
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField()
    good_tasks = models.ManyToManyField(ArchivedTask, related_name='archived_history_good_tasks', blank=True)
    bad_tasks = models.ManyToManyField(ArchivedTask, related_name='archived_history_bad_tasks', blank=True)
