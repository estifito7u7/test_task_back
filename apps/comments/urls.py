# urls.py
from rest_framework.routers import DefaultRouter
from .views import CommentViewSet, ReactionViewSet

router = DefaultRouter()
router.register(r'comments', CommentViewSet, basename='comment')
router.register(r'reactions', ReactionViewSet, basename='reaction')

urlpatterns = router.urls
