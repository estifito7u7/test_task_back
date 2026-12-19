import json
from core.realtime import RealtimeConsumer

class InvitationConsumer(RealtimeConsumer):
    async def connect(self):
        code = self.scope['url_route']['kwargs']['invite_code']
        await self.join(f'invite_{code}')

    async def send_invitation_update(self, event):
        await self.send(text_data=json.dumps({"type": "invitation_update"}))
