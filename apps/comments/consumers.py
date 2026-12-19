import json
from core.realtime import RealtimeConsumer

class CommentConsumer(RealtimeConsumer):
    async def connect(self):
        evidence_id = self.scope['url_route']['kwargs']['evidence_id']
        if await self.join(f'evidence_{evidence_id}'):
            await self.send(text_data=json.dumps({'type': 'connection_confirmed', 'evidence_id': evidence_id}))

    async def comment_event(self, event):
        key = 'comment_id' if event['action'] == 'deleted' else 'comment'
        await self.send(text_data=json.dumps({'type': event['action'], key: event[key]}))

    async def reaction_event(self, event):
        await self.send(text_data=json.dumps({'type': event['action'], 'reaction': event['reaction']}))
