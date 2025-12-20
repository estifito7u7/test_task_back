from django.contrib import admin
from .models import File

class FileAdmin(admin.ModelAdmin):
    list_display = ['id', 'evidence', 'file', 'uploaded_at']  # Cambié 'file' por 'filename'

admin.site.register(File, FileAdmin)
