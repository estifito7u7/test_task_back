from django.db import models
from datetime import datetime
from django.contrib.auth import get_user_model
from apps.columns.models import Column
from django.utils import timezone
import json

from apps.tags.models import Tag
from apps.projects.models import Project

User = get_user_model()  

class Task(models.Model):
    HIGH = 'High'
    MEDIUM = 'Medium'
    LOW = 'Low'
    
    PRIORITY_CHOICES = [
        (HIGH, 'High'),
        (MEDIUM, 'Medium'),
        (LOW, 'Low'),
    ]
    
    CREATED = 'Created'
    IN_PROGRESS = 'In_Progress'
    COMPLETED = 'Completed'
    
    STATUS_CHOICES = [
        (CREATED, 'Created'),
        (IN_PROGRESS, 'In_Progress'),
        (COMPLETED, 'Completed'),
    ]
    active = models.BooleanField(default=True)
    column = models.ForeignKey(Column, on_delete=models.CASCADE, related_name='tasks')
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='tasks',
        null=False,  
    )
    in_charge = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="taks_user_in_charge"
    )
    progress = models.FloatField(default=0.0)
    duration = models.PositiveIntegerField(default=1)
    parent = models.ForeignKey(
            'self',
            on_delete=models.CASCADE,
            null=True,
            blank=True,
            related_name="subtasks"
        )
    dependencies = models.ManyToManyField(
        "self",
        symmetrical=False,
        blank=True,
        related_name="dependents",
    )
    open = models.BooleanField(default=True)
    name = models.CharField(max_length=255)
    description = models.CharField(max_length=255)
    assign = models.ManyToManyField(
    User, 
    related_name='tasks',
    blank=True
)

    date_created = models.DateTimeField(default=datetime.now)
    priority = models.CharField(
        max_length=6, 
        choices=PRIORITY_CHOICES, 
        default=MEDIUM
    )
    status = models.CharField(
        max_length=12,  
        choices=STATUS_CHOICES,
        default=CREATED  
    )
    end_date = models.DateTimeField(null=False, blank=False)
    start_date = models.DateTimeField(null=True, blank=False)
    
    content = models.TextField(blank=True) 
    position = models.PositiveIntegerField(default=0)  
    is_evidence = models.BooleanField(default=False ,blank=False)
    tags = models.ManyToManyField(Tag, related_name='tasks', blank=True)
    def __str__(self):
        return self.name


class TaskChange(models.Model):
    task = models.ForeignKey(Task, related_name='changes', on_delete=models.CASCADE)
    change_type = models.CharField(max_length=100)  
    before_data = models.JSONField()
    after_data = models.JSONField() 
    timestamp = models.DateTimeField(default=timezone.now) 

    def __str__(self):
        return f"{self.change_type} - {self.timestamp}"
