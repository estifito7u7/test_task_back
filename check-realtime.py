"""Local smoke check: Redis + an authenticated handshake and heartbeat (no data edits)."""
import base64
import json
import os
import socket
import struct
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken
import redis

redis.Redis.from_url(os.environ.get('REDIS_URL', 'redis://127.0.0.1:6379/0'), socket_timeout=3).ping()
print('PASS Redis PING')
user = get_user_model().objects.filter(is_active=True).first()
if user is None:
    raise SystemExit('Create an active user before running the authenticated check.')
token = str(AccessToken.for_user(user))
key = base64.b64encode(os.urandom(16)).decode()
origin = settings.CORS_ALLOWED_ORIGINS[0]
with socket.create_connection(('127.0.0.1', 8000), timeout=5) as conn:
    conn.settimeout(5)
    request = '\r\n'.join([
        'GET /ws/notifications/ HTTP/1.1', 'Host: localhost:8000',
        'Upgrade: websocket', 'Connection: Upgrade', 'Sec-WebSocket-Version: 13',
        'Sec-WebSocket-Key: ' + key, 'Origin: ' + origin,
        'Sec-WebSocket-Protocol: task.v1, bearer.' + token, '', '',
    ])
    conn.sendall(request.encode())
    reader = conn.makefile('rb')
    status = reader.readline().decode().strip()
    assert '101' in status, status
    headers = {}
    while True:
        line = reader.readline()
        if line == b'\r\n': break
        name, value = line.decode().split(':', 1)
        headers[name.lower()] = value.strip()
    assert headers.get('sec-websocket-protocol') == 'task.v1'
    print('PASS authenticated WebSocket HTTP 101 / task.v1')

    def read_frame():
        first, second = reader.read(2)
        length = second & 127
        if length == 126: length = struct.unpack('!H', reader.read(2))[0]
        if length == 127: length = struct.unpack('!Q', reader.read(8))[0]
        return first & 15, reader.read(length)

    def send_frame(payload, opcode=1):
        mask = os.urandom(4)
        raw = payload.encode() if isinstance(payload, str) else payload
        assert len(raw) < 126
        conn.sendall(bytes([128 | opcode, 128 | len(raw)]) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(raw)))

    opcode, raw = read_frame()
    assert opcode == 1 and json.loads(raw)['type'] == 'unread_notifications'
    print('PASS initial notification snapshot (payload not logged)')
    send_frame(json.dumps({'type': 'ping'}))
    for _ in range(10):
        opcode, raw = read_frame()
        if opcode == 1 and json.loads(raw).get('type') == 'pong': break
    else: raise AssertionError('No pong received')
    print('PASS live ping/pong through Daphne + Redis')
    send_frame(struct.pack('!H', 1000), opcode=8)
