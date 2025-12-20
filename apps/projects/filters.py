import django_filters
from .models import Project

class ProjectFilter(django_filters.FilterSet):
    column_id = django_filters.NumberFilter(
        field_name="columns__id",
        lookup_expr="exact",
        label="Filtrar por ID de columna"
    )
    task_name = django_filters.CharFilter(
        field_name="columns__tasks__name",
        lookup_expr="icontains",
        label="Filtrar por nombre de tarea"
    )

    class Meta:
        model = Project
        fields = ['column_id', 'task_name']
