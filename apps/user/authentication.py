from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from django.conf import settings


class CookieJWTAuthentication(JWTAuthentication):

    def authenticate(self, request):
        # 1. Authorization header (Postman / mobile)
        header = self.get_header(request)
        if header is not None:
            raw_token = self.get_raw_token(header)
            if raw_token is not None:
                return self._authenticate_token(raw_token)

        # 2. Cookie (browser)
        raw_token = request.COOKIES.get(settings.SIMPLE_JWT['AUTH_COOKIE'])
        if raw_token is None:
            return None

        return self._authenticate_token(raw_token)

    def _authenticate_token(self, raw_token):
        try:
            validated_token = self.get_validated_token(raw_token)
            user = self.get_user(validated_token)
            return user, validated_token

        except (InvalidToken, TokenError):
            # 🔥 token vencido → deja que el refresh lo arregle
            return None

        except Exception:
            return None
