import asyncio
import json
import re
import time
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.db.models import Q
from apps.projects.models import Project
from apps.evidences.models import Evidence
from django.contrib.auth import get_user_model


class RealtimeConsumer(AsyncWebsocketConsumer):
    """Authenticated subscriptions with periodic and per-event authorization."""
    @database_sync_to_async
    def permitted(self):
        user = self.scope["user"]
        if not user.is_authenticated or not get_user_model().objects.filter(pk=user.pk, is_active=True).exists():
            return False
        params = self.scope.get("url_route", {}).get("kwargs", {})
        projects = Project.objects.filter(Q(in_charge_id=user.pk) | Q(assign__id=user.pk))
        if "project_id" in params:
            return projects.filter(pk=params["project_id"]).exists()
        if "evidence_id" in params:
            project_id = Evidence.objects.filter(pk=params["evidence_id"]).values_list("task__project_id", flat=True).first()
            return project_id is not None and projects.filter(pk=project_id).exists()
        if "invite_code" in params:
            code = params["invite_code"]
            if not re.fullmatch(r"[A-Z0-9]{8,20}", code):
                return False
            # Before a project exists the random invitation code is a capability.
            # Only invalidation events are sent; personal data stays in the HTTP API.
            return not Project.objects.filter(code=code).exists() or projects.filter(code=code).exists()
        return True

    async def join(self, group):
        self.joined_group = None
        self.expiry_task = None
        if not self.scope["user"].is_authenticated or self.scope.get("jwt_exp", 0) <= time.time():
            await self.close(code=4401)
            return False
        if not await self.permitted():
            await self.close(code=4403)
            return False
        await self.channel_layer.group_add(group, self.channel_name)
        self.joined_group = group
        await self.accept(subprotocol="task.v1")
        self.expiry_task = asyncio.create_task(self.expire())
        return True

    async def expire(self):
        await asyncio.sleep(max(0, self.scope["jwt_exp"] - time.time()))
        await self.close(code=4401)

    async def disconnect(self, code):
        if getattr(self, "expiry_task", None):
            self.expiry_task.cancel()
        if getattr(self, "joined_group", None):
            await self.channel_layer.group_discard(self.joined_group, self.channel_name)

    async def dispatch(self, message):
        if message["type"] not in ("websocket.connect", "websocket.disconnect") and getattr(self, "joined_group", None):
            if self.scope.get("jwt_exp", 0) <= time.time():
                await self.close(code=4401)
                return
            if not await self.permitted():
                await self.close(code=4403)
                return
        await super().dispatch(message)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data or len(text_data) > 4096:
            await self.close(code=1008)
            return
        try:
            data = json.loads(text_data)
        except (ValueError, TypeError):
            await self.close(code=1008)
            return
        if not isinstance(data, dict):
            await self.close(code=1008)
            return
        if data.get("type") == "ping":
            await self.send(text_data=json.dumps({"type": "pong"}))
        elif data.get("action") == "mark_all_read" and hasattr(self, "mark_all_as_read"):
            updated = await self.mark_all_as_read()
            if updated and hasattr(self, "after_mark_all_as_read"):
                await self.after_mark_all_as_read()

    async def send_project_reload(self, event):
        await self.send(text_data=json.dumps(event["data"]))

    async def send_task_event(self, event):
        await self.send(text_data=json.dumps(event["data"]))

    async def send_column_event(self, event):
        await self.send(text_data=json.dumps(event["data"]))
