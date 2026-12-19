import os
import random
import string
from datetime import timedelta
from django.utils import timezone
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.db import models
from django.db.models.functions import Lower


def user_photo_upload_path(instance, filename):
    if instance.email:
        return os.path.join(instance.email, 'profiles', filename)
    return os.path.join('anonymous', 'profiles', filename)


class UserAccountManager(BaseUserManager):
    def create_user(self, email, first_name, last_name, password=None, **extra_fields):
        if not email:
            raise ValueError("Email requerido")
        email = self.normalize_email(email).strip().lower()
        user = self.model(email=email, first_name=first_name, last_name=last_name, **extra_fields)
        user.set_password(password)
        user.save()
        return user

    def create_superuser(self, email, first_name, last_name, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, first_name, last_name, password, **extra_fields)


class UserAccount(AbstractBaseUser, PermissionsMixin):
    PROVIDER_LOCAL = 'local'
    PROVIDER_GOOGLE = 'google'
    PROVIDER_CHOICES = [
        (PROVIDER_LOCAL, 'Local'),
        (PROVIDER_GOOGLE, 'Google'),
    ]

    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    photo = models.ImageField(upload_to=user_photo_upload_path, null=True, blank=True)
    is_active = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    activation_code = models.CharField(max_length=6, null=True, blank=True)
    activation_code_expiry = models.DateTimeField(null=True, blank=True)
    auth_provider = models.CharField(max_length=20, choices=PROVIDER_CHOICES, default=PROVIDER_LOCAL)

    objects = UserAccountManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower('email'), name='user_email_ci_unique'),
        ]

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    def __str__(self):
        return self.email

    def generate_activation_code(self):
        self.activation_code = f"{random.randint(100000, 999999)}"
        self.activation_code_expiry = timezone.now() + timedelta(minutes=10)
        self.save()

    def regenerate_activation_code(self):
        self.activation_code = ''.join(random.choices(string.digits, k=6))
        self.activation_code_expiry = timezone.now() + timedelta(minutes=10)
        self.save()

    def is_activation_code_valid(self, code: str) -> bool:
        if self.activation_code != code:
            return False
        if not self.activation_code_expiry or timezone.now() > self.activation_code_expiry:
            return False
        return True
