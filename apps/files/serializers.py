from rest_framework import serializers
from .models import File
from apps.projects.access import require_project_access
import os
from core.images import IMAGE_EXTENSIONS, detect_image_format, optimize_image_upload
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
    def validate(self, attrs):
        evidence = attrs.get('evidence', getattr(self.instance, 'evidence', None))
        if evidence is None or evidence.task_id is None:
            raise serializers.ValidationError({'evidence': 'Se requiere una evidencia de proyecto.'})
        require_project_access(self.context['request'].user, evidence.task.project)
        return attrs
    class Meta:
        model = File
        fields = ['id', 'file', 'filename', 'extension', 'uploaded_at' ,'evidence' ,'user']

    def get_filename(self, obj):
        return os.path.splitext(obj.file.name)[0].split('/')[-1]  # nombre sin extensión ni ruta

    def get_extension(self, obj):
        return os.path.splitext(obj.file.name)[1].lower()  # extensión con punto (ej. .pdf)

    def validate_file(self, file):
        if file.size > 15 * 1024 * 1024:
            raise serializers.ValidationError('El archivo no debe superar los 15 MB.')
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

        detected_format = detect_image_format(file)
        if ext in IMAGE_EXTENSIONS or detected_format:
            return optimize_image_upload(file)

        return file
