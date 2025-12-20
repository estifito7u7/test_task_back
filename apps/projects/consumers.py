from channels.generic.websocket import AsyncWebsocketConsumer
import json

class ProjectConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        user = self.scope["user"]
        if user.is_anonymous:
            await self.close()
        else:
            self.group_name = f"user_{user.id}"
            await self.channel_layer.group_add(self.group_name, self.channel_name)
            await self.accept()


    async def disconnect(self, code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def send_project_reload(self, event):
        await self.send(text_data=json.dumps(event["data"]))



class InvitationConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.invite_code = self.scope["url_route"]["kwargs"]["invite_code"]
        self.group_name = f"invite_{self.invite_code}"

        # Unirse al grupo
        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )
        await self.accept()
        print(f"✅ Conectado al grupo de invitación: {self.group_name}")

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.group_name,
            self.channel_name
        )
        print(f"❌ Desconectado del grupo de invitación: {self.group_name}")

    async def receive(self, text_data):
        # Opcional: si querés manejar mensajes entrantes
        print("📩 Mensaje recibido en InvitationConsumer:", text_data)

    async def send_invitation_update(self, event):
        await self.send(text_data=json.dumps(event["data"]))