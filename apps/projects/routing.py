from django.urls import re_path
from .consumers import InvitationConsumer
websocket_urlpatterns = [
    re_path(r'^ws/invitations/(?P<invite_code>[A-Z0-9]{8,20})/$', InvitationConsumer.as_asgi()),
]
