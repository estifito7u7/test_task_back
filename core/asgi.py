import os

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

from django.core.asgi import get_asgi_application

application = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import OriginValidator
from django.conf import settings
from core.middleware import JWTAuthMiddlewareStack
from apps.projects.routing import websocket_urlpatterns as project_ws
from apps.task.routing import websocket_urlpatterns as task_ws
from apps.comments.routing import websocket_urlpatterns as comments_ws
from apps.notifications.routing import websocket_urlpatterns as notifications_ws  
application = ProtocolTypeRouter({
    "http": application,
    "websocket": OriginValidator(JWTAuthMiddlewareStack(
        URLRouter(
           notifications_ws+ project_ws + task_ws +comments_ws
        )
    ), settings.CORS_ALLOWED_ORIGINS),
})
