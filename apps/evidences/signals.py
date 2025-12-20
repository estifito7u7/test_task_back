
from django.db.models.signals import post_delete
from django.dispatch import receiver
from apps.files.models import File
import os

@receiver(post_delete, sender=File)
def delete_file_from_storage(sender, instance, **kwargs):
    if instance.file:
        if os.path.isfile(instance.file.path):
            os.remove(instance.file.path)
