# groups/serializers.py
from rest_framework import serializers
from .models import Group
from apps.user.models import UserAccount  # Ajusta la ruta si tu app se llama diferente

class UserSimpleSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source='get_full_name', read_only=True)

    class Meta:
        model = UserAccount
        fields = ['id', 'email', 'first_name', 'last_name', 'full_name', 'photo']

# groups/serializers.py
class GroupSerializer(serializers.ModelSerializer):
    members = UserSimpleSerializer(many=True, read_only=True)
    member_ids = serializers.PrimaryKeyRelatedField(
        queryset=UserAccount.objects.all(),
        many=True,
        write_only=True,
        required=False
    )
    created_by = UserSimpleSerializer(read_only=True)
    member_count = serializers.SerializerMethodField()

    class Meta:
        model = Group
        fields = [
            'id', 'name', 'code', 'members', 'member_ids',
            'created_by', 'member_count', 'created_at', 'updated_at'
        ]
        read_only_fields = ['code', 'created_at', 'updated_at', 'created_by']

    def get_member_count(self, obj):
        return obj.members.count()

    def create(self, validated_data):
        member_ids = validated_data.pop('member_ids', [])
        validated_data.pop('created_by', None)  # ← Línea clave

        request = self.context.get('request')
        group = Group.objects.create(
            created_by=request.user,
            **validated_data
        )
        if member_ids:
            group.members.set(member_ids)
        return group

    def update(self, instance, validated_data):
        member_ids = validated_data.pop('member_ids', None)
        validated_data.pop('created_by', None)  # También por seguridad en update

        instance.name = validated_data.get('name', instance.name)
        instance.save()

        if member_ids is not None:
            instance.members.set(member_ids)
        return instance