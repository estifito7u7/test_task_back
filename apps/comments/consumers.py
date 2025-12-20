# core/apps/comments/consumers.py - COMPLETO Y CORREGIDO
import json
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth import get_user_model
from .models import Comment, Reaction

User = get_user_model()

class CommentConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.evidence_id = self.scope['url_route']['kwargs']['evidence_id']
        self.group_name = f'evidence_{self.evidence_id}'
        
        print(f"🔌 WS CONNECT: Evidence {self.evidence_id}")
        
        # ✅ 1. ACEPTAR PRIMERO
        await self.accept()
        
        # 2. UNIR AL GRUPO
        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )
        
        # ✅ 3. ENVIAR DESPUÉS - TIPO CORREGIDO
        await self.send(text_data=json.dumps({
            'type': 'connection_confirmed',
            'evidence_id': self.evidence_id
        }))

    async def disconnect(self, close_code):
        print(f"🔌 WS DISCONNECT: Evidence {self.evidence_id}")
        await self.channel_layer.group_discard(
            self.group_name,
            self.channel_name
        )

    async def comment_event(self, event):
        action = event['action']
        
        if action == 'deleted':
            print(f"📨 WS COMMENT: {action} - {event['comment_id']}")
            await self.send(text_data=json.dumps({
                'type': action,
                'comment_id': event['comment_id']
            }))
        else:
            print(f"📨 WS COMMENT: {action} - {event['comment']['id']}")
            await self.send(text_data=json.dumps({
                'type': action,
                'comment': event['comment']
            }))
    async def reaction_event(self, event):
        """Maneja las reacciones (like/dislike)"""
        print(f"📨 WS REACTION: {event['action']}")
        await self.send(text_data=json.dumps({
            'type': event['action'],  # created, updated, removed
            'reaction': event['reaction']
        }))

    async def receive(self, text_data):
        text_data_json = json.loads(text_data)
        message_type = text_data_json['type']
        
        if message_type == 'ping':
            await self.send(text_data=json.dumps({'type': 'pong'}))