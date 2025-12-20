from django.urls import path
from .views import  ActivationView, CSRFTokenView, GoogleLoginView, LogoutView, PasswordResetConfirmView, PasswordResetRequestView, RefreshView, RegisterView, LoginView, MeView, ResendActivationCodeView, UserListView


urlpatterns = [
    path('register/', RegisterView.as_view(), name='register'),
    path('activate/', ActivationView.as_view(), name='activate'),  
    path('resend-activation/', ResendActivationCodeView.as_view(), name='resend-activation'),
    path('login/', LoginView.as_view(), name='login'),
    path('google-login/', GoogleLoginView.as_view(), name='google_login'),
    path('logout/', LogoutView.as_view(), name='logout'),  
    path("refresh/", RefreshView.as_view(), name="token_refresh"),
    path('me/', MeView.as_view(), name='me'),
    path('users/', UserListView.as_view(), name='users'),
    path('csrf/', CSRFTokenView.as_view(), name='csrf_token'),
      # URLs para restablecer contraseña
    path('password-reset/', PasswordResetRequestView.as_view(), name='password_reset'),
    path('password-reset-confirm/<uidb64>/<token>/', PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
]
