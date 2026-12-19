from rest_framework import serializers
from django.contrib.auth import authenticate
from .models import UserAccount
from core.images import optimize_image_upload

class RegisterSerializer(serializers.ModelSerializer):
    re_password = serializers.CharField(write_only=True)
    password = serializers.CharField(write_only=True)
    photo = serializers.ImageField(required=False, allow_null=True, write_only=True)

    class Meta:
        model = UserAccount
        fields = ['first_name', 'last_name', 'email', 'password', 're_password', 'photo']

    def validate(self, attrs):
        if attrs['password'] != attrs['re_password']:
            raise serializers.ValidationError({"password": "Las contraseñas no coinciden."})
        return attrs

    def validate_email(self, email):
        return email.strip().lower()

    def validate_photo(self, photo):
        if photo is None:
            return None
        return optimize_image_upload(photo)

    def create(self, validated_data):
        validated_data.pop('re_password')
        password = validated_data.pop('password')
        user = UserAccount(**validated_data)
        user.set_password(password)
        user.is_active = False  
        user.save()
        return user

class UserSerializer(serializers.ModelSerializer):
    photo = serializers.SerializerMethodField()

    class Meta:
        model = UserAccount
        fields = ['id', 'email', 'first_name', 'last_name', 'photo']

    def get_photo(self, obj):
        request = self.context.get('request')
        if obj.photo and request:
            return request.build_absolute_uri(obj.photo.url)
        return None
    

    
class ActivationCodeSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(max_length=6)

class ResendActivationCodeSerializer(serializers.Serializer):
    email = serializers.EmailField()    

class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    new_password = serializers.CharField(min_length=6)
class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        email = data.get('email')
        password = data.get('password')

        try:
            user_obj = UserAccount.objects.get(email__iexact=email.strip())
        except UserAccount.DoesNotExist:
            raise serializers.ValidationError("Credenciales inválidas.")

    
        if user_obj.auth_provider == UserAccount.PROVIDER_GOOGLE:
            raise serializers.ValidationError(
                "Esta cuenta está registrada con Google. Por favor inicia sesión con Google."
            )

        user = authenticate(username=email, password=password)

        if not user:
            raise serializers.ValidationError("Credenciales inválidas.")

        if not user.is_active:
            raise serializers.ValidationError("Tu cuenta no está activada. Revisa tu correo.")

        data['user'] = user
        return data

class ProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserAccount
        fields = ['first_name', 'last_name', 'photo']
        extra_kwargs = {
            'first_name': {'allow_blank': False},
            'last_name': {'allow_blank': False},
        }

    def validate_photo(self, photo):
        if photo is None:
            return None
        return optimize_image_upload(photo)
