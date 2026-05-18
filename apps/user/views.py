from rest_framework.views import APIView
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
from apps.user.serializers import (
    ActivationCodeSerializer, PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer, RegisterSerializer,
    ResendActivationCodeSerializer, UserSerializer, LoginSerializer
)
import requests
from rest_framework_simplejwt.tokens import UntypedToken
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from email.mime.image import MIMEImage
from django.core.cache import cache
from django.contrib.auth.password_validation import validate_password


def set_access_cookie(response, access_token: str):
    response.set_cookie(
        key=settings.SIMPLE_JWT.get("AUTH_COOKIE", "access_token"),
        value=access_token,
        httponly=True,
        secure=settings.SIMPLE_JWT.get("AUTH_COOKIE_SECURE", not settings.DEBUG),
        samesite=settings.SIMPLE_JWT.get("AUTH_COOKIE_SAMESITE", "Lax"),
        path=settings.SIMPLE_JWT.get("AUTH_COOKIE_PATH", "/"),
        domain=settings.SIMPLE_JWT.get("AUTH_COOKIE_DOMAIN"),
        max_age=60 * 10,  # ACCESS_TOKEN_LIFETIME = 10 minutos
    )


def set_refresh_cookie(response, refresh_token: str):
    response.set_cookie(
        key=settings.SIMPLE_JWT.get("AUTH_COOKIE_REFRESH", "refresh_token"),
        value=refresh_token,
        httponly=settings.SIMPLE_JWT.get("AUTH_COOKIE_HTTP_ONLY", True),
        secure=settings.SIMPLE_JWT.get("AUTH_COOKIE_SECURE", not settings.DEBUG),
        samesite=settings.SIMPLE_JWT.get("AUTH_COOKIE_SAMESITE", "Lax"),
        path=settings.SIMPLE_JWT.get("AUTH_COOKIE_PATH", "/"),
        domain=settings.SIMPLE_JWT.get("AUTH_COOKIE_DOMAIN"),
        max_age=60 * 60 * 24 * 7,  # ejemplo 7 días
    )

    
# ====================== CSRF ======================
class CSRFTokenView(APIView):
    permission_classes = [permissions.AllowAny]
    def get(self, request):
        return Response({"csrfToken": get_token(request)})

# ====================== LOGIN ======================
class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        s = LoginSerializer(data=request.data)
        if not s.is_valid():
            return Response(s.errors, status=400)

        user = s.validated_data['user']
        refresh = RefreshToken.for_user(user)
        access = str(refresh.access_token)

        response = Response({
            "access": access,
            "user": UserSerializer(user).data
        })

        set_access_cookie(response, access)
        set_refresh_cookie(response, str(refresh))

        return response



# ====================== GOOGLE LOGIN ======================




class GoogleLoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):

        token = request.data.get("token")

        if not token:
            return Response({"error": "No token"}, 400)

        try:

            # ✅ VERIFICAR TOKEN
            info = id_token.verify_oauth2_token(
                token,
                google_requests.Request()
            )

            # ✅ VALIDAR CLIENT ID MANUALMENTE
            if info["aud"] != settings.GOOGLE_CLIENT_ID:
                return Response(
                    {"error": "CLIENT_ID incorrecto"},
                    400
                )

            email = info["email"]

            user, created = UserAccount.objects.get_or_create(
                email=email,
                defaults={
                    "first_name": info.get("given_name", ""),
                    "last_name": info.get("family_name", ""),
                    "is_active": True,
                    "auth_provider": UserAccount.PROVIDER_GOOGLE
                }
            )

            refresh = RefreshToken.for_user(user)

            response = Response({
                "access": str(refresh.access_token),
                "user": UserSerializer(user).data
            })

            set_access_cookie(response, str(refresh.access_token))
            set_refresh_cookie(response, str(refresh))

            return response


        except Exception as e:

            print("GOOGLE LOGIN ERROR:", str(e))

            return Response(
                {"error": str(e)},
                status=400
            )





# ====================== REFRESH ======================
class RefreshView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        refresh_cookie_name = settings.SIMPLE_JWT.get("AUTH_COOKIE_REFRESH", "refresh_token")
        refresh_token = request.COOKIES.get(refresh_cookie_name)
        if not refresh_token:
            return Response({"detail": "No refresh token"}, status=401)

        try:
            old_refresh = RefreshToken(refresh_token)

            # rotación manual si no lo haces por settings
            old_refresh.blacklist()
            new_refresh = RefreshToken.for_user(UserAccount.objects.get(id=old_refresh["user_id"]))
            access = str(new_refresh.access_token)

            response = Response({"access": access}, status=200)
            set_access_cookie(response, access)
            set_refresh_cookie(response, str(new_refresh))
            return response
        except Exception:
            return Response({"detail": "Refresh inválido o expirado"}, status=401)



# ====================== LOGOUT ======================
class LogoutView(APIView):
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
        if UserAccount.objects.filter(email=request.data.get("email"), auth_provider=UserAccount.PROVIDER_GOOGLE).exists():
            return Response({"error": "Correo Google"}, 400)
        s = RegisterSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, 400)
        user = s.save(auth_provider=UserAccount.PROVIDER_LOCAL)
        user.generate_activation_code()
        html = render_to_string('emails/activation_code.html', {
            'user': user, 'code': user.activation_code,
            'frontend_url': 'http://localhost:3000', 'logo_cid': 'logo'
        })
        msg = EmailMultiAlternatives('Código', strip_tags(html), settings.DEFAULT_FROM_EMAIL, [user.email])
        msg.attach_alternative(html, "text/html")
        with open('apps/user/static/user/img/logo.png', 'rb') as f:
            logo = MIMEImage(f.read())
            logo.add_header('Content-ID', '<logo>')
            msg.attach(logo)
        msg.send()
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
            user.regenerate_activation_code()
            return Response({"message": "Reenviado"})
        except UserAccount.DoesNotExist:
            return Response({"error": "No existe"}, 404)

# ====================== PASSWORD RESET ======================
class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request):
        s = PasswordResetRequestSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, 400)
        email = s.validated_data['email'].lower()
        key = f"reset_{email}"
        if cache.get(key, 0) >= 5: return Response({"error": "Límite"}, 429)
        try:
            user = UserAccount.objects.get(email=email)
            cache.set(key, cache.get(key, 0)+1, 900)
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = PasswordResetTokenGenerator().make_token(user)
            url = f"http://localhost:3000/reset-password/{uid}/{token}/"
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
                cache.delete(f"reset_{user.email}")
                return Response({"message": "Cambiada"}, 200)
            return Response({"error": "Token malo"}, 400)
        except Exception:
            return Response({"error": "Error"}, 400)
