from rest_framework_simplejwt.authentication import JWTAuthentication
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import UserAccount


def mark_user_seen(user):
    now = timezone.now()
    cutoff = now - timedelta(minutes=2)
    if user.last_seen_at is None or user.last_seen_at < cutoff:
        UserAccount.objects.filter(pk=user.pk).filter(
            Q(last_seen_at__isnull=True) | Q(last_seen_at__lt=cutoff)
        ).update(last_seen_at=now)
        user.last_seen_at = now


class CookieJWTAuthentication(JWTAuthentication):
    """Compatibility import: API access requires an explicit Bearer token.

    Refresh cookies are accepted only by the CSRF-protected session endpoints.
    """
    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            mark_user_seen(result[0])
        return result
