from rest_framework import serializers
from .models import File
import os
from django.contrib.auth import get_user_model
User  = get_user_model()

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'photo']


class UploadedFileSerializer(serializers.ModelSerializer):
    filename = serializers.SerializerMethodField()
    extension = serializers.SerializerMethodField()
    user = UserSerializer(read_only=True)
    class Meta:
        model = File
        fields = ['id', 'file', 'filename', 'extension', 'uploaded_at' ,'evidence' ,'user']

    def get_filename(self, obj):
        return os.path.splitext(obj.file.name)[0].split('/')[-1]  # nombre sin extensión ni ruta

    def get_extension(self, obj):
        return os.path.splitext(obj.file.name)[1].lower()  # extensión con punto (ej. .pdf)

    def validate_file(self, file):
        # Validación de tamaño
        # max_size = 15 * 1024 * 1024  # 10MB
        # if file.size > max_size:
        #     raise serializers.ValidationError("El archivo no debe superar los 10 MB.")

        # Validación de extensión
        valid_extensions = [
            '.jpg', '.jpeg', '.png', '.gif',
            '.pdf', '.doc', '.docx',
            '.xls', '.xlsx',
            '.mp4', '.avi', '.mov',
        ]
        ext = os.path.splitext(file.name)[1].lower()
        if ext not in valid_extensions:
            raise serializers.ValidationError(f"Extensión de archivo no permitida: {ext}")

        return file
