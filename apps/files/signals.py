import os
import shutil
from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver
from .models import File, Evidence
from django.conf import settings

@receiver([post_save, post_delete], sender=File)
def update_is_files(sender, instance, **kwargs):
    evidence = instance.evidence
    evidence.is_files = evidence.files.exists()
    evidence.save()

@receiver(post_delete, sender=File)
def delete_file_from_storage(sender, instance, **kwargs):
    if instance.file and instance.file.path and os.path.isfile(instance.file.path):
        os.remove(instance.file.path)

@receiver(pre_save, sender=File)
def auto_delete_old_file_on_change(sender, instance, **kwargs):
    if not instance.pk:
        return
    try:
        old_file = File.objects.get(pk=instance.pk).file
    except File.DoesNotExist:
        return
    if old_file != instance.file and os.path.isfile(old_file.path):
        os.remove(old_file.path)

@receiver(post_delete, sender=Evidence)
def delete_evidence_folder(sender, instance, **kwargs):
    folder = os.path.join(settings.MEDIA_ROOT, 'evidence_files', str(instance.id))
    if os.path.isdir(folder):
        shutil.rmtree(folder)