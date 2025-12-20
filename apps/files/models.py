from django.db import models
from apps.evidences.models import Evidence
from django.contrib.auth import get_user_model
User = get_user_model()

def evidence_upload_path(instance, filename):
    if instance.user and instance.user.email:
        return f"{instance.user.email}/evidence_files/{instance.evidence.id}/{filename}"
    return f"anonymous/evidence_files/{instance.evidence.id}/{filename}"


class File(models.Model):
    evidence = models.ForeignKey(Evidence, related_name='files', on_delete=models.CASCADE)
    file = models.FileField(upload_to=evidence_upload_path)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="files"  
    )
  

    def __str__(self):
        return f"Evidencia #{self.evidence.id} - {self.filename}"
