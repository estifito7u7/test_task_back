import base64
import binascii
import uuid
from django.core.files.base import ContentFile
from rest_framework import serializers
from django.contrib.auth import get_user_model
from apps.columns.models import Column
from apps.columns.serializers import ColumnSerializer
from apps.tags.models import Tag
from apps.tags.serializers import TagSerializer
from apps.templates.models import Template
from .models import ArchivedProject, Project, ProjectInvitation
from apps.project_permissions.models import ProjectPermission
from django.utils.timezone import now
User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'photo']


class ProjectSerializer(serializers.ModelSerializer):
    columns = ColumnSerializer(many=True, read_only=True)
    in_charge = UserSerializer(read_only=True)
    in_charge_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), source="in_charge", write_only=True
    )
    assign = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), many=True
    )
    template = serializers.PrimaryKeyRelatedField(
        queryset=Template.objects.all(),
        required=False,
        allow_null=True,
    )
    # Fuente canónica: Tag.project (related_name='project_tags').
    # Se sincroniza también el M2M project.tags para compatibilidad.
    tags = TagSerializer(many=True, source='project_tags', required=False)

    # Para lectura
    permissions = serializers.SerializerMethodField()

    # Para escritura
    class PermissionInputSerializer(serializers.Serializer):
        user = serializers.IntegerField()
        permissions = serializers.ListField(child=serializers.CharField())

    permissions_input = serializers.ListField(
        child=PermissionInputSerializer(),
        write_only=True,
        required=False
    )

    class Meta:
        model = Project
        fields = '__all__'

    def to_internal_value(self, data):
        """
        Convertir base64 de 'photo' a archivo real.
        """
        photo = data.get("photo")
        if isinstance(photo, str) and photo.startswith("data:image"):
            try:
                format, imgstr = photo.split(";base64,")
                ext = format.split("/")[-1]
                file_name = f"{uuid.uuid4()}.{ext}"
                data["photo"] = ContentFile(base64.b64decode(imgstr), name=file_name)
            except (ValueError, TypeError, binascii.Error):
                raise serializers.ValidationError({"photo": "Imagen en base64 inválida."})
        return super().to_internal_value(data)

    def get_permissions(self, obj):
        grouped = {}
        for perm in ProjectPermission.objects.filter(project=obj):
            grouped.setdefault(perm.user_id, []).append(perm.permission)
        return [{"user": uid, "permissions": perms} for uid, perms in grouped.items()]

    def _save_permissions(self, project, permissions_data):
        if not permissions_data:
            return
        ProjectPermission.objects.filter(project=project).delete()
        for item in permissions_data:
            for perm in item.get('permissions', []):
                ProjectPermission.objects.create(
                    user_id=item['user'],
                    project=project,
                    permission=perm
                )

    def create(self, validated_data):
        tags_data = validated_data.pop('project_tags', [])
        assign_data = validated_data.pop('assign', [])
        template = validated_data.pop('template', None)
        permissions_data = validated_data.pop('permissions_input', None)

        project = Project.objects.create(**validated_data)

        # Invitaciones previas
        invitations = ProjectInvitation.objects.filter(code=project.code)
        invited_users = [inv.user for inv in invitations]
        project.assign.set(set(assign_data + invited_users))
        invitations.delete()

        # Tags
        if tags_data:
            created_tags = []
            for tag in tags_data:
                created_tags.append(
                    Tag.objects.create(
                        project=project,
                        name=tag.get('name'),
                        color=tag.get('color', '#000000'),
                    )
                )
            project.tags.set(created_tags)

        # Columns desde template
        if template:
            Column.objects.bulk_create([
                Column(name=name, project=project) for name in template.columns or []
            ])

        self._save_permissions(project, permissions_data)
        return project

    def update(self, instance, validated_data):
        # ✅ Convertir imagen base64 si viene así
        photo = validated_data.get("photo")
        if isinstance(photo, str) and photo.startswith("data:image"):
            try:
                format, imgstr = photo.split(";base64,")
                ext = format.split("/")[-1]
                file_name = f"{uuid.uuid4()}.{ext}"
                validated_data["photo"] = ContentFile(base64.b64decode(imgstr), name=file_name)
            except (ValueError, TypeError, binascii.Error):
                raise serializers.ValidationError({"photo": "Imagen en base64 inválida."})

        tags_data = validated_data.pop('project_tags', None)
        assign_data = validated_data.pop('assign', None)
        template = validated_data.pop('template', None)
        permissions_data = validated_data.pop('permissions_input', None)

        # Actualizar campos normales
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        # Actualizar active según end_date
        if instance.end_date and instance.end_date > now():
            instance.active = True
        else:
            instance.active = False

        # Guardar cambios
        instance.save()

        # Actualizar template y columnas si cambió
        if template and template != instance.template:
            instance.columns.all().delete()
            Column.objects.bulk_create([
                Column(name=name, project=instance) for name in template.columns or []
            ])
            instance.template = template
            instance.save(update_fields=['template'])

        # Actualizar asignaciones
        if assign_data is not None:
            instance.assign.set(assign_data)

        # Actualizar tags
        if tags_data is not None:
            new_tag_names = {tag['name'] for tag in tags_data}
            Tag.objects.filter(project=instance).exclude(name__in=new_tag_names).delete()
            synced_tags = []
            for tag in tags_data:
                tag_obj, _ = Tag.objects.update_or_create(
                    project=instance,
                    name=tag.get('name'),
                    defaults={'color': tag.get('color', '#000000')}
                )
                synced_tags.append(tag_obj)
            instance.tags.set(synced_tags)

        # Actualizar permisos
        self._save_permissions(instance, permissions_data)

        return instance


class ArchivedProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = ArchivedProject
        fields = '__all__'  # O los campos que necesites
