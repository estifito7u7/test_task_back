# apps.py
from django.apps import AppConfig

class TemplatesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.templates'  

    def ready(self):
        import apps.templates.signals 
