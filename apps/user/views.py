# from rest_framework.views import APIView
# from rest_framework.response import Response
# from rest_framework import status, permissions
# from rest_framework_simplejwt.tokens import RefreshToken,TokenError
# from django.core.mail import send_mail
# from django.conf import settings
# from google.oauth2 import id_token
# from google.auth.transport import requests as google_requests
# from django.conf import settings
# from django.core.files.base import ContentFile
# import requests
# import secrets
# from django.middleware.csrf import get_token
# from datetime import timedelta
# from django.utils import timezone
# from django.contrib.auth.hashers import make_password
# from .models import UserAccount
# from apps.user.serializers import ActivationCodeSerializer, PasswordResetConfirmSerializer, PasswordResetRequestSerializer, RegisterSerializer, ResendActivationCodeSerializer, UserSerializer, LoginSerializer
# from django.utils.encoding import force_bytes, force_str
# from django.contrib.auth.tokens import PasswordResetTokenGenerator
# from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
# from django.core.mail import EmailMultiAlternatives
# from django.template.loader import render_to_string
# from django.utils.html import strip_tags
# from email.mime.image import MIMEImage
# from django.core.cache import cache
# from django.contrib.auth.password_validation import validate_password, ValidationError
# import re


# # Token generator único
# token_generator = PasswordResetTokenGenerator()

# # Patrón de contraseña (8 caracteres, minúscula, mayúscula, número, sin carácter especial)
# PASSWORD_PATTERN = re.compile(r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,}$')
# # Limite de reintentos por email
# MAX_ATTEMPTS = 5
# ATTEMPT_TIMEOUT = 15 * 60  # 15 minutos
# TOKEN_EXPIRATION = 30 * 60  # 30 minutos (opcional si se guarda en cache)


# import logging

# logger = logging.getLogger(__name__)

# def validate_new_password(new_password: str, old_password: str, user: UserAccount):
#     """
#     Validación mínima de contraseña:
#     - Al menos 8 caracteres
#     - Al menos una mayúscula, una minúscula y un número
#     - No debe ser igual a la contraseña anterior
#     """
#     if not PASSWORD_PATTERN.match(new_password):
#         return False, "La contraseña debe tener al menos 8 caracteres, una mayúscula, una minúscula y un número."
#     if user.check_password(new_password):
#         return False, "La nueva contraseña no puede ser igual a la anterior."
#     return True, ""


# CODE_EXPIRATION_MINUTES = 10
# RESEND_LIMIT = 3  # número máximo de reenvíos por hora



# class CSRFTokenView(APIView):
#     """
#     Vista para obtener el token CSRF.
#     - Fuerza la creación de la cookie `csrftoken`
#     - Devuelve el token en JSON (útil en desarrollo)
#     - Totalmente segura y pública
#     """
#     permission_classes = [permissions.AllowAny]

#     def get(self, request):
#         try:
#             # Forzar creación del token CSRF
#             csrf_token = get_token(request)

#             logger.debug(f"CSRF token generado para sesión: {request.session.session_key or 'anónima'}")

#             return Response(
#                 {
#                     "message": "CSRF cookie configurada correctamente.",
#                     "csrfToken": csrf_token,  # Solo en desarrollo
#                     "debug": settings.DEBUG
#                 },
#                 status=status.HTTP_200_OK
#             )
#         except Exception as e:
#             logger.error(f"Error al generar CSRF token: {str(e)}")
#             return Response(
#                 {"error": "No se pudo generar el token CSRF."},
#                 status=status.HTTP_500_INTERNAL_SERVER_ERROR
#             )
# class RegisterView(APIView):
#     permission_classes = [permissions.AllowAny]

#     def post(self, request):
#         email = request.data.get("email")
#         if UserAccount.objects.filter(email=email, auth_provider=UserAccount.PROVIDER_GOOGLE).exists():
#             return Response(
#                 {"error": "Este correo está registrado con Google. Por favor inicia sesión con Google."},
#                 status=status.HTTP_400_BAD_REQUEST
#             )

#         serializer = RegisterSerializer(data=request.data)
#         if serializer.is_valid():
#             user = serializer.save(auth_provider=UserAccount.PROVIDER_LOCAL)
#             user.generate_activation_code()

#             # Renderizar template HTML con logo inline
#             html_content = render_to_string(
#                 'emails/activation_code.html',
#                 {
#                     'user': user,
#                     'code': user.activation_code,
#                     'frontend_url': 'http://localhost:3000',  # o tu URL real
#                     'year': 2025,
#                     'logo_cid': 'logo',
#                 }
#             )
#             text_content = strip_tags(html_content)

#             email_message = EmailMultiAlternatives(
#                 subject='Código de activación',
#                 body=text_content,
#                 from_email=settings.DEFAULT_FROM_EMAIL,
#                 to=[user.email],
#             )
#             email_message.attach_alternative(html_content, "text/html")

#             # Adjuntar logo como inline
#             logo_path = 'apps/user/static/user/img/logo.png'
#             with open(logo_path, 'rb') as f:
#                 logo = MIMEImage(f.read())
#                 logo.add_header('Content-ID', '<logo>')
#                 email_message.attach(logo)

#             email_message.send(fail_silently=False)

#             return Response(
#                 {"message": "Usuario registrado. Revisa tu correo y activa tu cuenta con el código."},
#                 status=status.HTTP_201_CREATED
#             )
#         return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# class ActivationView(APIView):
#     permission_classes = [permissions.AllowAny]

#     def post(self, request):
#         serializer = ActivationCodeSerializer(data=request.data)
#         if serializer.is_valid():
#             email = serializer.validated_data['email']
#             code = serializer.validated_data['code']
#             try:
#                 user = UserAccount.objects.get(email=email)
#                 if user.is_activation_code_valid(code):
#                     user.is_active = True
#                     user.activation_code = None
#                     user.activation_code_expiry = None
#                     user.save()
#                     return Response({"message": "Cuenta activada correctamente."}, status=200)
#                 return Response({"error": "Código incorrecto o expirado."}, status=400)
#             except UserAccount.DoesNotExist:
#                 return Response({"error": "Usuario no encontrado."}, status=404)
#         return Response(serializer.errors, status=400)


# class ResendActivationCodeView(APIView):
#     permission_classes = [permissions.AllowAny]

#     def post(self, request):
#         serializer = ResendActivationCodeSerializer(data=request.data)
#         if serializer.is_valid():
#             email = serializer.validated_data['email']
#             try:
#                 user = UserAccount.objects.get(email=email)
#                 if user.is_active:
#                     return Response({"message": "Cuenta ya está activada."}, status=400)

#                 user.regenerate_activation_code()

#                 html_content = render_to_string(
#                     'emails/activation_code.html',
#                     {
#                         'user': user,
#                         'code': user.activation_code,
#                         'frontend_url': 'http://localhost:3000',
#                         'year': 2025,
#                         'logo_cid': 'logo',
#                     }
#                 )
#                 text_content = strip_tags(html_content)

#                 email_message = EmailMultiAlternatives(
#                     subject='Nuevo código de activación',
#                     body=text_content,
#                     from_email=settings.DEFAULT_FROM_EMAIL,
#                     to=[user.email],
#                 )
#                 email_message.attach_alternative(html_content, "text/html")

#                 logo_path = 'apps/user/static/user/img/logo.png'
#                 with open(logo_path, 'rb') as f:
#                     logo = MIMEImage(f.read())
#                     logo.add_header('Content-ID', '<logo>')
#                     email_message.attach(logo)

#                 email_message.send(fail_silently=False)
#                 return Response({"message": "Nuevo código enviado al correo."})
#             except UserAccount.DoesNotExist:
#                 return Response({"error": "Usuario no encontrado."}, status=404)
#         return Response(serializer.errors, status=400)


# class PasswordResetRequestView(APIView):
#     permission_classes = [permissions.AllowAny]

#     def post(self, request):
#         serializer = PasswordResetRequestSerializer(data=request.data)
#         if serializer.is_valid():
#             email = serializer.validated_data['email'].lower()
#             cache_key = f"password_reset_{email}"
#             attempts = cache.get(cache_key, 0)

#             if attempts >= MAX_ATTEMPTS:
#                 return Response(
#                     {"error": "Has superado el límite de intentos. Intenta más tarde."},
#                     status=429
#                 )

#             try:
#                 user = UserAccount.objects.get(email=email)

#                 # Incrementar intentos solo si existe usuario
#                 cache.set(cache_key, attempts + 1, timeout=ATTEMPT_TIMEOUT)

#                 # Generar UID y token
#                 uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
#                 token = token_generator.make_token(user)
#                 reset_url = f"http://localhost:3000/reset-password/{uidb64}/{token}/"

#                 # Renderizar contenido HTML usando template
#                 html_content = render_to_string(
#                     "emails/password_reset.html",
#                     {"user": user, "reset_url": reset_url}
#                 )
#                 text_content = (
#                     f"Hola {user.first_name},\n\n"
#                     f"Usa este enlace para restablecer tu contraseña (válido 30 min):\n{reset_url}\n\n"
#                     "Si no solicitaste esto, ignora este correo."
#                 )

#                 # Enviar correo HTML
#                 email_message = EmailMultiAlternatives(
#                     subject="Restablecer contraseña",
#                     body=text_content,
#                     from_email=settings.DEFAULT_FROM_EMAIL,
#                     to=[user.email],
#                 )
#                 email_message.attach_alternative(html_content, "text/html")
#                 email_message.send(fail_silently=False)

#             except UserAccount.DoesNotExist:
#                 # No existe usuario: no hacer nada, ni aumentar intentos ni enviar correo
#                 return Response(
#                     {"error": "No se pudo enviar el correo de recuperación."},
#                     status=status.HTTP_400_BAD_REQUEST
#                 )

#             return Response(
#                 {"message": "Se envió un enlace de recuperación al correo proporcionado."},
#                 status=status.HTTP_200_OK
#             )

#         return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# class PasswordResetConfirmView(APIView):
#     permission_classes = [permissions.AllowAny]

#     def post(self, request, uidb64, token):
#         serializer = PasswordResetConfirmSerializer(data=request.data)
#         if serializer.is_valid():
#             try:
#                 uid = force_str(urlsafe_base64_decode(uidb64))
#                 user = UserAccount.objects.get(pk=uid)

#                 # Verificar token
#                 if not token_generator.check_token(user, token):
#                     return Response({"error": "Token inválido o expirado."}, status=status.HTTP_400_BAD_REQUEST)

#                 new_password = serializer.validated_data['new_password']

#                 # Validar contraseña con Django validators
#                 try:
#                     validate_password(new_password, user)
#                 except Exception as e:
#                     return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

#                 # Guardar nueva contraseña y limpiar token
#                 user.password = make_password(new_password)
#                 user.save()

#                 # Opcional: limpiar cache de intentos
#                 cache.delete(f"password_reset_{user.email}")

#                 return Response({"message": "Contraseña actualizada correctamente."}, status=status.HTTP_200_OK)

#             except (UserAccount.DoesNotExist, ValueError, TypeError):
#                 return Response({"error": "Token inválido o usuario no válido."}, status=status.HTTP_400_BAD_REQUEST)

#         return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)





# class LoginView(APIView):
#     permission_classes = [permissions.AllowAny]

#     def post(self, request):
#         serializer = LoginSerializer(data=request.data)
#         if serializer.is_valid():
#             user = serializer.validated_data['user']
#             token = RefreshToken.for_user(user)
            
#             # Crear respuesta con el token de acceso y datos del usuario
#             response = Response({
#         "access": str(token.access_token),
#         "user": UserSerializer(user).data
#     }, status=200)

#         response.set_cookie(
#             'refresh',
#             str(token),
#             httponly=True,
#             secure=not settings.DEBUG,
#             samesite='Lax',          # ← LAX, no None
#             path='/',
#             max_age=7*24*3600
#         )
#         return response
        
#         return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)



# class GoogleLoginView(APIView):
#     permission_classes = [permissions.AllowAny]

#     def post(self, request):
#         token = request.data.get("token")

#         if not token:
#             return Response({"error": "Token no proporcionado."}, status=status.HTTP_400_BAD_REQUEST)

#         try:
#             idinfo = id_token.verify_oauth2_token(token, google_requests.Request(), settings.GOOGLE_CLIENT_ID)

#             email = idinfo.get("email")
#             first_name = idinfo.get("given_name", "")
#             last_name = idinfo.get("family_name", "")
#             email_verified = idinfo.get("email_verified", False)
#             photo = idinfo.get("picture", None)

#             if not email_verified:
#                 return Response({"error": "Correo no verificado por Google."}, status=status.HTTP_400_BAD_REQUEST)

#             if UserAccount.objects.filter(email=email, auth_provider=UserAccount.PROVIDER_LOCAL).exists():
#                 return Response(
#                     {"error": "Este correo está registrado como cuenta local. Por favor inicia sesión con tu contraseña."},
#                     status=status.HTTP_400_BAD_REQUEST
#                 )

#             user, created = UserAccount.objects.get_or_create(email=email, defaults={
#                 "first_name": first_name,
#                 "last_name": last_name,
#                 "is_active": True,
#                 "auth_provider": UserAccount.PROVIDER_GOOGLE
#             })

#             if not created:
#                 user.first_name = first_name
#                 user.last_name = last_name
#                 user.is_active = True
#                 user.auth_provider = UserAccount.PROVIDER_GOOGLE

#             if photo:
#                 try:
#                     response = requests.get(photo)
#                     if response.status_code == 200:
#                         user.photo.save(
#                             f"{user.email}_google.jpg",
#                             ContentFile(response.content),
#                             save=False
#                         )
#                 except Exception:
#                     pass

#             user.save()

#             refresh = RefreshToken.for_user(user)

#             # Crear respuesta con el token de acceso y datos del usuario
#             response = Response({
#                 "user": UserSerializer(user).data,
#                 "access": str(refresh.access_token),
#                 "created": created
#             }, status=status.HTTP_200_OK)

#             # Establecer el token de refresco como cookie httpOnly
#             response.set_cookie(
#                 key='refresh',
#                 value=str(refresh),
#                 httponly=True,
#                 secure=settings.SIMPLE_JWT['AUTH_COOKIE_SECURE'],
#                 samesite=settings.SIMPLE_JWT['AUTH_COOKIE_SAMESITE'],
#                 max_age=settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds()
#             )

#             return response

#         except ValueError:
#             return Response({"error": "Token inválido."}, status=status.HTTP_400_BAD_REQUEST)

# class LogoutView(APIView):
#     permission_classes = [permissions.IsAuthenticated]

#     def post(self, request):
#         refresh_token = request.COOKIES.get('refresh')  # Obtener desde cookie

#         if not refresh_token:
#             return Response({"error": "No se proporcionó el refresh token."}, status=status.HTTP_400_BAD_REQUEST)

#         try:
#             token = RefreshToken(refresh_token)
#             token.blacklist()  # Invalidar el token de refresco
#             response = Response({"message": "Sesión cerrada exitosamente."}, status=status.HTTP_205_RESET_CONTENT)
#             response.delete_cookie('refresh')  # Eliminar la cookie
#             return response
#         except TokenError:
#             response = Response({"error": "Token inválido o expirado."}, status=status.HTTP_400_BAD_REQUEST)
#             response.delete_cookie('refresh')  # Eliminar la cookie incluso si el token es inválido
#             return response
        
# class RefreshView(APIView):
#     permission_classes = [permissions.AllowAny]

#     def post(self, request):
#         refresh_token = request.COOKIES.get('refresh')
#         if not refresh_token:
#             return Response({"error": "No refresh token"}, status=400)

#         try:
#             token = RefreshToken(refresh_token)
#             access = str(token.access_token)

#             response = Response({"access": access}, status=200)
#             # ← ROTA SIEMPRE (seguridad)
#             if settings.SIMPLE_JWT.get('ROTATE_REFRESH_TOKENS', True):
#                 token.blacklist()
#                 new_refresh = str(RefreshToken.for_user(token['user_id']))
#                 response.set_cookie(
#                     'refresh',
#                     new_refresh,
#                     httponly=True,
#                     secure=not settings.DEBUG,
#                     samesite='Lax',
#                     max_age=7*24*3600
#                 )
#             return response

#         except TokenError as e:
#             response = Response({"error": str(e)}, status=401)
#             response.delete_cookie('refresh')
#             return response

# class MeView(APIView):
#     permission_classes = [permissions.IsAuthenticated]

#     def get(self, request):
#         serializer = UserSerializer(request.user)
#         return Response(serializer.data)

# class UserListView(APIView):
    

#     def get(self, request):
#         users = UserAccount.objects.all()
#         serializer = UserSerializer(users, many=True)
#         return Response(serializer.data)
# apps/user/views.py  ←  VERSIÓN ULTRA-LIMPIA SIN COOKIES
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
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from email.mime.image import MIMEImage
from django.core.cache import cache
from django.contrib.auth.password_validation import validate_password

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
        if not s.is_valid(): return Response(s.errors, 400)
        user = s.validated_data['user']
        refresh = RefreshToken.for_user(user)
        return Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": UserSerializer(user).data
        })

# ====================== GOOGLE LOGIN ======================
class GoogleLoginView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request):
        token = request.data.get("token")
        if not token: return Response({"error": "Falta token"}, 400)
        try:
            info = id_token.verify_oauth2_token(token, google_requests.Request(), settings.GOOGLE_CLIENT_ID)
            email = info["email"]
            if not info.get("email_verified"): return Response({"error": "No verificado"}, 400)
            if UserAccount.objects.filter(email=email, auth_provider=UserAccount.PROVIDER_LOCAL).exists():
                return Response({"error": "Cuenta local"}, 400)

            user, created = UserAccount.objects.get_or_create(
                email=email,
                defaults={
                    "first_name": info.get("given_name", ""),
                    "last_name": info.get("family_name", ""),
                    "is_active": True,
                    "auth_provider": UserAccount.PROVIDER_GOOGLE
                }
            )
            user.first_name = info.get("given_name", user.first_name)
            user.last_name = info.get("family_name", user.last_name)
            photo = info.get("picture")
            if photo and not user.photo:
                r = pyrequests.get(photo)
                if r.status_code == 200:
                    user.photo.save(f"{email}_google.jpg", ContentFile(r.content), save=False)
            user.save()

            refresh = RefreshToken.for_user(user)
            return Response({
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserSerializer(user).data,
                "created": created
            })
        except ValueError:
            return Response({"error": "Token inválido"}, 400)

# ====================== REFRESH ======================
class RefreshView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request):
        refresh = request.data.get("refresh")
        if not refresh: return Response({"error": "Falta refresh"}, 400)
        try:
            token = RefreshToken(refresh)
            return Response({"access": str(token.access_token)})
        except TokenError:
            return Response({"error": "Refresh inválido"}, 401)

# ====================== LOGOUT ======================
class LogoutView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request):
        return Response({"message": "OK - Borra localStorage en frontend"})

# ====================== ME ======================
class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    def get(self, request):
        return Response(UserSerializer(request.user).data)

# ====================== LIST USERS ======================
class UserListView(APIView):
    def get(self, request):
        return Response(UserSerializer(UserAccount.objects.all(), many=True).data)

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