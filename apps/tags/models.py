from django.db import models
from django.core.validators import RegexValidator


hex_color_validator = RegexValidator(
    regex=r'^#(?:[0-9a-fA-F]{3}){1,2}$',
    message='El color debe estar en formato HEX, por ejemplo #ff5733.'
)

class Tag(models.Model):
    project = models.ForeignKey(
       'projects.Project',
        on_delete=models.CASCADE,
        related_name='project_tags',
        null=True
    )
    name = models.CharField(max_length=50)
    color = models.CharField(
        max_length=7,
        default='#000000',
        validators=[hex_color_validator],
    )

    class Meta:
      
        def __str__(self):
            return f"{self.name} ({self.color})"
