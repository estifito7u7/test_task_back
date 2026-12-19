from rest_framework.views import APIView
from rest_framework.authentication import SessionAuthentication
from rest_framework.throttling import ScopedRateThrottle
from django.db import transaction
from rest_framework.response import Response
from rest_framework import status, permissions
from rest_framework_simplejwt.tokens import RefreshToken, TokenError
from django.conf import settings
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from django.core.files.base import ContentFile
import requests as pyrequests
from django.middleware.csrf import get_token
from django.contrib.auth.hashers import make_password
from .models import UserAccount
from .authentication import mark_user_seen
from apps.user.serializers import (
    ProfileUpdateSerializer, ActivationCodeSerializer, PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer, RegisterSerializer,
    ResendActivationCodeSerializer, UserSerializer, LoginSerializer
)
import requests
from rest_framework_simplejwt.tokens import UntypedToken
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from django.utils.encoding import force_bytes, force_str
from django.utils import timezone
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from email.mime.image import MIMEImage
from django.core.cache import cache
from django.contrib.auth.password_validation import validate_password
import logging
import smtplib


logger = logging.getLogger(__name__)


def _build_activation_email(user):
    html = render_to_string('emails/activation_code.html', {
        'user': user,
        'code': user.activation_code,
        'frontend_url': settings.FRONTEND_URL,
        'logo_cid': 'logo',
        'year': timezone.now().year,
    })
    message = EmailMultiAlternatives(
        'Código de activación',
        strip_tags(html),
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
    )
    message.attach_alternative(html, 'text/html')
    with open(settings.BASE_DIR / 'apps/user/static/user/img/logo.png', 'rb') as logo_file:
        logo = MIMEImage(logo_file.read())
    logo.add_header('Content-ID', '<logo>')
    message.attach(logo)
    return message


class CookieSessionView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "session"
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        SessionAuthentication().enforce_csrf(request)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response


def set_refresh_cookie(response, refresh_token: str):
    response.set_cookie(
        key=settings.SIMPLE_JWT.get("AUTH_COOKIE_REFRESH", "refresh_token"),
        value=refresh_token,
        httponly=True,
        secure=settings.SIMPLE_JWT.get("AUTH_COOKIE_SECURE", not settings.DEBUG),
        samesite=settings.SIMPLE_JWT.get("AUTH_COOKIE_SAMESITE", "Lax"),
        path=settings.SIMPLE_JWT.get("AUTH_COOKIE_PATH", "/"),
        domain=settings.SIMPLE_JWT.get("AUTH_COOKIE_DOMAIN"),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
    )

    
# ====================== CSRF ======================
class CSRFTokenView(CookieSessionView):
    permission_classes = [permissions.AllowAny]
    def get(self, request):
        return Response({"csrfToken": get_token(request)})

# ====================== LOGIN ======================
class LoginView(CookieSessionView):
    throttle_scope = "login"
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get('email')
        if isinstance(email, str):
            user = UserAccount.objects.filter(email__iexact=email.strip()).first()
            if user and user.auth_provider == UserAccount.PROVIDER_GOOGLE:
                return Response(
                    {
                        "code": "account_provider_conflict",
                        "error": "Este correo está registrado con Google. Inicia sesión con Google.",
                    },
                    status.HTTP_409_CONFLICT,
                )
        s = LoginSerializer(data=request.data)
        if not s.is_valid():
            return Response(s.errors, status=400)

        user = s.validated_data['user']
        mark_user_seen(user)
        refresh = RefreshToken.for_user(user)
        access = str(refresh.access_token)

        response = Response({
            "access": access,
            "user": UserSerializer(user).data
        })

        set_refresh_cookie(response, str(refresh))

        return response



# ====================== GOOGLE LOGIN ======================




class GoogleLoginView(CookieSessionView):
    throttle_scope = "login"
    permission_classes = [permissions.AllowAny]

    def post(self, request):

        token = request.data.get("token")

        if not token:
            return Response({"error": "No token"}, 400)

        try:

            info = id_token.verify_oauth2_token(
                token,
                google_requests.Request()
            )

            if info["aud"] != settings.GOOGLE_CLIENT_ID:
                return Response(
                    {"error": "CLIENT_ID incorrecto"},
                    400
                )

            email = info.get("email")
            if not isinstance(email, str) or not email.strip():
                return Response({"error": "Google no devolvió un correo válido."}, status.HTTP_400_BAD_REQUEST)
            email = email.strip().lower()

            user = UserAccount.objects.filter(email__iexact=email).first()
            if user is None:
                user, created = UserAccount.objects.get_or_create(
                    email=email,
                    defaults={
                        "first_name": info.get("given_name", ""),
                        "last_name": info.get("family_name", ""),
                        "is_active": True,
                        "auth_provider": UserAccount.PROVIDER_GOOGLE
                    }
                )
            if user.auth_provider != UserAccount.PROVIDER_GOOGLE:
                return Response(
                    {
                        "code": "account_provider_conflict",
                        "error": "Este correo ya está registrado con contraseña. Inicia sesión con tu correo y contraseña.",
                    },
                    status.HTTP_409_CONFLICT,
                )

            if not user.is_active:
                return Response({"detail": "Cuenta desactivada"}, status=401)
            mark_user_seen(user)
            refresh = RefreshToken.for_user(user)

            response = Response({
                "access": str(refresh.access_token),
                "user": UserSerializer(user).data
            })

            set_refresh_cookie(response, str(refresh))

            return response


        except Exception as e:

            print("GOOGLE LOGIN ERROR:", str(e))

            return Response(
                {"error": str(e)},
                status=400
            )





# ====================== REFRESH ======================
class RefreshView(CookieSessionView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        refresh_cookie_name = settings.SIMPLE_JWT.get("AUTH_COOKIE_REFRESH", "refresh_token")
        refresh_token = request.COOKIES.get(refresh_cookie_name)
        if not refresh_token:
            return Response({"detail": "No refresh token"}, status=401)

        try:
            with transaction.atomic():
                old_refresh = RefreshToken(refresh_token)
                user = UserAccount.objects.get(id=old_refresh["user_id"], is_active=True)
                # The unique blacklist entry allows only one rotation to consume a token.
                _, consumed = old_refresh.blacklist()
                if not consumed:
                    raise TokenError("Refresh already consumed")
                new_refresh = RefreshToken.for_user(user)
                access = str(new_refresh.access_token)
            response = Response({"access": access}, status=200)
            set_refresh_cookie(response, str(new_refresh))
            return response
        except (TokenError, UserAccount.DoesNotExist, KeyError):
            return Response({"detail": "Refresh invalido o expirado"}, status=401)



# ====================== LOGOUT ======================
class LogoutView(CookieSessionView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        refresh_cookie_name = settings.SIMPLE_JWT.get("AUTH_COOKIE_REFRESH", "refresh_token")
        refresh_token = request.COOKIES.get(refresh_cookie_name)
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except TokenError:
                pass

        response = Response({"message": "Logout exitoso"}, status=200)
        cookie_path = settings.SIMPLE_JWT.get("AUTH_COOKIE_PATH", "/")
        cookie_domain = settings.SIMPLE_JWT.get("AUTH_COOKIE_DOMAIN")
        response.delete_cookie(settings.SIMPLE_JWT.get("AUTH_COOKIE", "access_token"), path=cookie_path, domain=cookie_domain)
        response.delete_cookie(settings.SIMPLE_JWT.get("AUTH_COOKIE_REFRESH", "refresh_token"), path=cookie_path, domain=cookie_domain)
        return response



# ====================== ME ======================
class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request):
        serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user, context={'request': request}).data)


    def get(self, request):
        serializer = UserSerializer(request.user, context={"request": request})
        return Response(serializer.data, status=200)


# ====================== LIST USERS ======================
class UserListView(APIView):

    def get(self, request):

        users = UserAccount.objects.all()

        serializer = UserSerializer(
            users,
            many=True,
            context={'request': request}
        )

        return Response(serializer.data)


# ====================== REGISTER ======================
class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request):
        if settings.EMAIL_BACKEND == 'django.core.mail.backends.smtp.EmailBackend' and not settings.EMAIL_HOST_PASSWORD:
            logger.error('Activation email is not configured: EMAIL_HOST_PASSWORD is missing')
            return Response({"error": "El servicio de correo no está disponible."}, status.HTTP_503_SERVICE_UNAVAILABLE)
        email = request.data.get("email")
        if isinstance(email, str) and UserAccount.objects.filter(email__iexact=email.strip()).exists():
            return Response(
                {
                    "code": "account_provider_conflict",
                    "error": "Este correo ya está registrado. Inicia sesión con el método que usaste al crear la cuenta.",
                },
                status.HTTP_409_CONFLICT,
            )
        s = RegisterSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, 400)
        user = None
        try:
            with transaction.atomic():
                user = s.save(auth_provider=UserAccount.PROVIDER_LOCAL)
                user.generate_activation_code()
                msg = _build_activation_email(user)
                if msg.send(fail_silently=False) != 1:
                    raise smtplib.SMTPException('Email backend did not accept the message')
        except (OSError, smtplib.SMTPException):
            if user and user.photo:
                try:
                    user.photo.storage.delete(user.photo.name)
                except (OSError, ValueError):
                    logger.exception('Failed to remove photo after registration rollback')
            logger.exception('Activation email delivery failed')
            return Response({"error": "No se pudo enviar el correo de activación. Inténtalo más tarde."}, status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"message": "Revisa correo"}, 201)

# ====================== ACTIVATION ======================
class ActivationView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request):
        s = ActivationCodeSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, 400)
        try:
            user = UserAccount.objects.get(email=s.validated_data['email'])
            if user.is_activation_code_valid(s.validated_data['code']):
                user.is_active = True
                user.activation_code = None
                user.save()
                return Response({"message": "Activado"}, 200)
            return Response({"error": "Código malo"}, 400)
        except UserAccount.DoesNotExist:
            return Response({"error": "No existe"}, 404)

# ====================== RESEND CODE ======================
class ResendActivationCodeView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request):
        s = ResendActivationCodeSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, 400)
        try:
            user = UserAccount.objects.get(email=s.validated_data['email'])
            if user.is_active: return Response({"message": "Ya activado"}, 400)
            if settings.EMAIL_BACKEND == 'django.core.mail.backends.smtp.EmailBackend' and not settings.EMAIL_HOST_PASSWORD:
                logger.error('Activation email is not configured: EMAIL_HOST_PASSWORD is missing')
                return Response({"error": "El servicio de correo no está disponible."}, status.HTTP_503_SERVICE_UNAVAILABLE)
            user.regenerate_activation_code()
            try:
                message = _build_activation_email(user)
                sent = message.send(fail_silently=False)
            except (OSError, smtplib.SMTPException):
                logger.exception('Activation email delivery failed')
                return Response({"error": "No se pudo reenviar el código. Inténtalo más tarde."}, status.HTTP_503_SERVICE_UNAVAILABLE)
            if sent != 1:
                return Response({"error": "No se pudo reenviar el código. Inténtalo más tarde."}, status.HTTP_503_SERVICE_UNAVAILABLE)
            return Response({"message": "Reenviado"})
        except UserAccount.DoesNotExist:
            return Response({"error": "No existe"}, 404)

# ====================== PASSWORD RESET ======================
class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request):
        s = PasswordResetRequestSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, 400)
        email = s.validated_data['email'].strip().lower()
        key = f"reset_{email}"
        if cache.get(key, 0) >= 5: return Response({"error": "Límite"}, 429)
        try:
            user = UserAccount.objects.get(email__iexact=email)
            if settings.EMAIL_BACKEND == 'django.core.mail.backends.smtp.EmailBackend' and not settings.EMAIL_HOST_PASSWORD:
                logger.error('Password reset email is not configured: EMAIL_HOST_PASSWORD is missing')
                return Response({"error": "El servicio de correo no está disponible."}, status.HTTP_503_SERVICE_UNAVAILABLE)
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = PasswordResetTokenGenerator().make_token(user)
            url = f"{settings.FRONTEND_URL}/reset-password/{uid}/{token}/"
            html = render_to_string('emails/password_reset.html', {
                'user': user,
                'reset_url': url,
            })
            message = EmailMultiAlternatives(
                'Restablece tu contraseña',
                f'Hola {user.first_name},\n\nAbre este enlace para restablecer tu contraseña:\n{url}\n\nSi no solicitaste este cambio, ignora este correo.',
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
            )
            message.attach_alternative(html, 'text/html')
            try:
                sent = message.send(fail_silently=False)
            except (OSError, smtplib.SMTPException):
                logger.exception('Password reset email delivery failed')
                return Response({"error": "No se pudo enviar el correo de recuperación. Inténtalo más tarde."}, status.HTTP_503_SERVICE_UNAVAILABLE)
            if sent != 1:
                logger.error('Password reset email backend did not accept the message')
                return Response({"error": "No se pudo enviar el correo de recuperación. Inténtalo más tarde."}, status.HTTP_503_SERVICE_UNAVAILABLE)
            cache.set(key, cache.get(key, 0) + 1, 900)
            return Response({"message": "Enviado"}, 200)
        except UserAccount.DoesNotExist:
            return Response({"error": "Error"}, 400)

class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request, uidb64, token):
        s = PasswordResetConfirmSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, 400)
        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = UserAccount.objects.get(pk=uid)
            if PasswordResetTokenGenerator().check_token(user, token):
                user.set_password(s.validated_data['new_password'])
                user.save()
                cache.delete(f"reset_{user.email.lower()}")
                return Response({"message": "Cambiada"}, 200)
            return Response({"error": "Token malo"}, 400)
        except Exception:
            return Response({"error": "Error"}, 400)
