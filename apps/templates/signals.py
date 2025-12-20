import os
from django.db.models.signals import post_delete, post_migrate
from django.dispatch import receiver
from .models import Template

# Eliminar imagen del template al borrar
@receiver(post_delete, sender=Template)
def delete_template_image(sender, instance, **kwargs):
    if instance.image:
        image_path = instance.image.path
        if os.path.isfile(image_path):
            os.remove(image_path)

# Crear plantillas por defecto después de migrar
@receiver(post_migrate)
def create_default_templates(sender, **kwargs):
    if sender.name != 'apps.templates':
        return

    default_templates = [
        {
            'name': 'Plantilla Básica',
            'description': 'Una plantilla sencilla para comenzar.',
            'columns': ['Por hacer', 'En progreso', 'Hecho'],
            'user': None,  # Plantilla pública
        },
        {
            'name': 'Plantilla Vacia',
            'description': 'Plantilla vacía',
            'columns': [],
            'user': None,
        },
    ]

    for template_data in default_templates:
        Template.objects.get_or_create(name=template_data['name'], defaults=template_data)
