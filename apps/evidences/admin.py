from django.contrib import admin
from .models import Evidence

@admin.register(Evidence)
class EvidenceAdmin(admin.ModelAdmin):
    list_display = ('id', 'comment', 'is_files')
    search_fields = ('comment',)
