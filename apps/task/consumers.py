import json
from core.realtime import RealtimeConsumer

class TaskConsumer(RealtimeConsumer):
    async def connect(self):
        project_id = self.scope['url_route']['kwargs']['project_id']
        if await self.join(f'project_{project_id}'):
            await self.send(text_data=json.dumps({"type": "connected", "project": project_id}))
