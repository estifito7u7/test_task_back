from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.tags.models import Tag


@receiver(post_save, sender=Tag)
def sync_project_tags_m2m_on_save(sender, instance, **kwargs):
    """
    Mantiene sincronizado Project.tags (M2M legacy) con Tag.project (fuente canónica).
    """
    if instance.project_id:
        instance.project.tags.add(instance)


@receiver(post_delete, sender=Tag)
def sync_project_tags_m2m_on_delete(sender, instance, **kwargs):
    if instance.project_id:
        instance.project.tags.remove(instance)
