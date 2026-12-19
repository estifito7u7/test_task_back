from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from apps.user.authentication import mark_user_seen


@database_sync_to_async
def authenticate_access(raw):
    auth = JWTAuthentication()
    token = auth.get_validated_token(raw)
    user = auth.get_user(token)
    mark_user_seen(user)
    return user, token["exp"]


class JWTAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        scope = dict(scope)
        scope["user"] = AnonymousUser()
        scope["jwt_exp"] = 0
        protocols = scope.get("subprotocols", [])
        credentials = [p[7:] for p in protocols if p.startswith("bearer.")]
        if "task.v1" in protocols and len(credentials) == 1:
            try:
                scope["user"], scope["jwt_exp"] = await authenticate_access(credentials[0])
            except (AuthenticationFailed, TokenError, KeyError, ValueError):
                pass
        return await super().__call__(scope, receive, send)


def JWTAuthMiddlewareStack(inner):
    return JWTAuthMiddleware(inner)
