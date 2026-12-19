from django.db import IntegrityError, transaction
from django.db import models as dj_models
from django.db.models import Exists, OuterRef
from rest_framework import viewsets, status, serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from .models import Template, TemplateImport, TemplateRating
from .serializers import TemplateSerializer, TemplateRatingSerializer

class TemplateViewSet(viewsets.ModelViewSet):
    serializer_class = TemplateSerializer
    queryset = Template.objects.all()
    permission_classes = [IsAuthenticatedOrReadOnly]
    def get_queryset(self):
            user = self.request.user if self.request.user.is_authenticated else None
            user_id = self.request.query_params.get('user_id')
            published = self.request.query_params.get('published')
            search = self.request.query_params.get('search')  # <-- parámetro search
            qs = Template.objects.select_related('user')
            if user:
                qs = qs.annotate(
                    has_imported=Exists(
                        TemplateImport.objects.filter(source_id=OuterRef('pk'), user=user)
                    )
                )

            # Filtrar por templates publicados o no
            if published is not None:
                if published.lower() == 'true':
                    qs = qs.filter(published=True)
                    if user:
                        qs = qs.exclude(user=user)  # Oculta mis propios templates publicados
                elif published.lower() == 'false':
                    qs = qs.filter(published=False)

            # Filtrar por user_id
            if user_id:
                qs = qs.filter(dj_models.Q(user_id=user_id) | dj_models.Q(user__isnull=True))

            # Filtrar por search en el nombre
            if search:
                qs = qs.filter(name__icontains=search.strip())

            return qs.order_by("-id")  # últimos primero

    @action(detail=True, methods=['post'])
    def publish(self, request, pk=None):
        template = self.get_object()
        if template.user != request.user:
            return Response({'detail': 'No tienes permiso'}, status=status.HTTP_403_FORBIDDEN)
        template.published = True
        template.save()
        return Response({'status': 'Template publicado'}, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'])
    def unpublish(self, request, pk=None):
        template = self.get_object()
        if template.user != request.user:
            return Response({'detail': 'No tienes permiso'}, status=status.HTTP_403_FORBIDDEN)
        template.published = False
        template.save()
        return Response({'status': 'Template despublicado'}, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'])
    def rate(self, request, pk=None):
        template = self.get_object()
        if not template.published:
            return Response({'detail': 'Solo puedes calificar templates publicados.'}, status=status.HTTP_400_BAD_REQUEST)
        if not TemplateImport.objects.filter(source=template, user=request.user).exists():
            return Response(
                {'detail': 'Debes importar el template antes de calificarlo.', 'code': 'template_not_imported'},
                status=status.HTTP_403_FORBIDDEN,
            )
        rating_value = request.data.get('rating')
        try:
            rating_value = float(rating_value)
            if not (0 <= rating_value <= 5):
                raise ValueError()
        except (TypeError, ValueError):
            return Response({'detail': 'El rating debe ser un número entre 0 y 5.'}, status=status.HTTP_400_BAD_REQUEST)

        # Crear o actualizar rating
        rating, _ = TemplateRating.objects.update_or_create(
            template=template,
            user=request.user,
            defaults={"rating": rating_value}
        )
        return Response({'status': 'Template calificado'}, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'])
    def import_template(self, request, pk=None):
        original = self.get_object()
        if not original.published:
            return Response(
                {'detail': 'Solo puedes importar templates publicados.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                TemplateImport.objects.create(source=original, user=request.user)

                base_name = f"Importado - {original.name}"
                new_name = base_name
                counter = 1
                while Template.objects.filter(name=new_name).exists():
                    new_name = f"{base_name} ({counter})"
                    counter += 1

                imported = Template.objects.create(
                    name=new_name,
                    description=original.description,
                    user=request.user,
                    published=False,
                    image=original.image,
                    columns=original.columns,
                )
        except IntegrityError:
            if not TemplateImport.objects.filter(source=original, user=request.user).exists():
                raise
            return Response(
                {'detail': 'Ya importaste este template.', 'code': 'already_imported'},
                status=status.HTTP_409_CONFLICT,
            )

        return Response({
            'status': 'Template importado correctamente',
            'template_id': imported.id,
            'name': imported.name,
        }, status=status.HTTP_201_CREATED)
    

    
class TemplateRatingViewSet(viewsets.ModelViewSet):
    serializer_class = TemplateRatingSerializer

    def get_queryset(self):
        return TemplateRating.objects.filter(user=self.request.user)

    def create(self, request, *args, **kwargs):
        template_id = request.data.get('template')
        template = Template.objects.filter(id=template_id, published=True).first()
        if not template:
            raise serializers.ValidationError('Template no publicado o no existe')
        if not TemplateImport.objects.filter(source=template, user=request.user).exists():
            return Response(
                {'detail': 'Debes importar el template antes de calificarlo.', 'code': 'template_not_imported'},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Buscar si ya existe calificación para este usuario y template
        existing_rating = TemplateRating.objects.filter(
            user=request.user,
            template=template
        ).first()

        if existing_rating:
            # Actualizar la calificación existente
            existing_rating.rating = request.data.get('rating')
            existing_rating.save()
            serializer = self.get_serializer(existing_rating)
            return Response(serializer.data, status=status.HTTP_200_OK)

        # Crear nueva calificación
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(user=request.user, template=template)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        if serializer.instance.user != self.request.user:
            raise serializers.ValidationError('Solo puedes editar tus propias calificaciones')
        
        # Verifica que el template siga publicado
        if not serializer.instance.template.published:
            raise serializers.ValidationError('No puedes calificar un template no publicado')
        if not TemplateImport.objects.filter(
            source=serializer.instance.template, user=self.request.user
        ).exists():
            raise PermissionDenied('Debes importar el template antes de calificarlo.')
        
        serializer.save()
