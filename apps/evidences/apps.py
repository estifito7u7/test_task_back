from django.apps import AppConfig

class EvidencesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.evidences'

    def ready(self):
        import apps.evidences.signals
