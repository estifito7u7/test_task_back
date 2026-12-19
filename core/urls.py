"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf.urls.static import static
from django.conf import settings
from core.media import protected_media
urlpatterns = [

   path('auth/', include('apps.user.urls')),
    path('api/', include('apps.projects.urls')),
    path('api/', include('apps.columns.urls')),
    path('api/', include('apps.task.urls')),
    path('api/workspace/', include('apps.workspace.urls')),
    path('api/', include('apps.notifications.urls')),
    path('api/', include('apps.evidences.urls')),
      path('api/', include('apps.files.urls')),
    path('api/', include('apps.user.urls')),
      path('api/', include('apps.tags.urls')),
        path('api/', include('apps.comments.urls')),
           path('api/', include('apps.templates.urls')),
            path('api/', include('apps.reviewTask.urls')),
              path('api/', include('apps.project_permissions.urls')),
                 path('api/', include('apps.groups.urls')),
    path('admin/', admin.site.urls),
    path('media/<path:path>', protected_media, name='protected-media'),
]
