from rest_framework import serializers
from .models import Group
from apps.user.models import UserAccount

class UserSimpleSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    photo = serializers.SerializerMethodField()

    class Meta:
        model = UserAccount
        fields = [
            'id',
            'name',
            'email',
            'photo',
        ]

    def get_name(self, obj):
        full_name = f"{obj.first_name} {obj.last_name}".strip()
        return full_name or obj.email.split("@")[0]

    def get_photo(self, obj):
        request = self.context.get('request')
        if obj.photo and request:
            return request.build_absolute_uri(obj.photo.url)
        return None



class GroupSerializer(serializers.ModelSerializer):
    members = UserSimpleSerializer(many=True, read_only=True)
    member_ids = serializers.PrimaryKeyRelatedField(
        queryset=UserAccount.objects.all(),
        many=True,
        write_only=True,
        required=False
    )
    created_by = UserSimpleSerializer(read_only=True)
    member_count = serializers.IntegerField(read_only=True)  # ← Cambiado
    is_owner = serializers.SerializerMethodField(read_only=True)

    class Meta:
            model = Group
            fields = ['id', 'name', 'code', 'members', 'member_ids',
                    'created_by', 'member_count', 'is_owner',
                    'created_at', 'updated_at']
            read_only_fields = ['code', 'created_at', 'updated_at', 
                            'created_by', 'member_count', 'is_owner']

 
    def get_member_count(self, obj):
        # Si ya viene annotated desde la view, lo usa; si no, cuenta
        return getattr(obj, 'member_count', obj.members.count())

    def get_is_owner(self, obj):
        request = self.context.get('request')
        if request and request.user:
            return obj.created_by == request.user
        return False

    def create(self, validated_data):
            member_ids = validated_data.pop('member_ids', [])
            
            # Aquí ponemos created_by UNA SOLA VEZ
            group = Group.objects.create(
                created_by=self.context['request'].user,
                **validated_data
            )
            
            if member_ids:
                group.members.set(member_ids)
                
            return group

    def update(self, instance, validated_data):
        # Actualiza todos los campos editables que vengan (no solo name)
        for attr, value in validated_data.items():
            if attr not in ['member_ids']:  # member_ids se maneja aparte
                setattr(instance, attr, value)

        instance.save()

        # Manejo especial de miembros
        member_ids = validated_data.get('member_ids')
        if member_ids is not None:
            # Opcional: solo el owner puede cambiar miembros
            if instance.created_by != self.context['request'].user:
                raise serializers.ValidationError(
                    {"member_ids": "Solo el creador puede modificar los miembros"}
                )
            instance.members.set(member_ids)

        return instance