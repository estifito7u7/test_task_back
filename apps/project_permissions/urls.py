# project_permissions/urls.py
from django.urls import path
from .views import UserProjectPermissionsProject

urlpatterns = [
    # ... otras urls
  
    path('projects/<int:project_id>/permissions/', UserProjectPermissionsProject.as_view(), name='my_project_permissions_project'),
]
