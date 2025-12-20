# urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import TemplateRatingViewSet, TemplateViewSet

router = DefaultRouter()
router.register(r'templates', TemplateViewSet, basename='template')
router.register(r'template-ratings', TemplateRatingViewSet, basename='template-rating')
urlpatterns = [
    path('', include(router.urls)),
]
