from django.urls import re_path
from apps.task.consumers import TaskConsumer

websocket_urlpatterns = [
    re_path(r'^ws/projects/(?P<project_id>\d+)/$', TaskConsumer.as_asgi()),
]
