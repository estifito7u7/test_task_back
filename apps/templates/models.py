
# Create your models here.
from django.db import models
import os
from apps.columns.models import Column  # si tienes un archivo column.py
from django.db.models import JSONField
from django.contrib.auth import get_user_model
User = get_user_model()


def template_upload_path(instance, filename):
    if instance.user and instance.user.email:
        return os.path.join(instance.user.email, 'templates', instance.name, filename)
    return os.path.join('anonymous', 'templates', instance.name, filename)

class Template(models.Model):
    name = models.CharField(max_length=255, unique=True)
    description = models.TextField()
    image = models.FileField(upload_to=template_upload_path, null=True, blank=True)
    columns = models.JSONField(blank=True, default=list)  
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="templates"  
    )
    published = models.BooleanField(default=False)

    def __str__(self):
        return self.name

    @property
    def average_rating(self):
        ratings = self.ratings.all()
        if not ratings.exists():
            return 0.0
        return round(ratings.aggregate(models.Avg('rating'))['rating__avg'], 2)


class TemplateRating(models.Model):
    template = models.ForeignKey('Template', on_delete=models.CASCADE, related_name='ratings')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    rating = models.FloatField()

    class Meta:
        unique_together = ('template', 'user')  

    def __str__(self):
        return f'{self.user.email} rating {self.rating} for {self.template.name}'


class TemplateImport(models.Model):
    source = models.ForeignKey(Template, on_delete=models.CASCADE, related_name='imports')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='template_imports')

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['source', 'user'],
                name='unique_template_import_per_user',
            ),
        ]
