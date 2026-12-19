from datetime import timedelta
from zoneinfo import ZoneInfo
from django.db.models import Q, F, Case, When, Value, IntegerField, Count
from django.utils import timezone
from .models import Task


def assigned_tasks(user):
    return Task.objects.filter(assign=user, active=True, project__active=True).filter(
        Q(project__in_charge=user) | Q(project__assign=user)
    ).filter(column__project_id=F('project_id')).distinct()


def filter_assigned_tasks(queryset, filters, now):
    for word in filters.get('search', '').split():
        condition = Q(name__icontains=word) | Q(description__icontains=word) | Q(project__name__icontains=word)
        if word.isdigit():
            condition |= Q(pk=int(word))
        queryset = queryset.filter(condition)
    for key in ('status', 'priority', 'project'):
        if filters.get(key):
            queryset = queryset.filter(**{key: filters[key]})
    due = filters.get('due', '')
    if due:
        queryset = queryset.exclude(status=Task.COMPLETED)
        today = now.astimezone(ZoneInfo('America/Costa_Rica')).replace(hour=0, minute=0, second=0, microsecond=0)
        if due == 'overdue':
            queryset = queryset.filter(end_date__lt=now)
        elif due == 'today':
            queryset = queryset.filter(end_date__gte=today, end_date__lt=today + timedelta(days=1))
        elif due == 'week':
            queryset = queryset.filter(end_date__gte=today, end_date__lt=today + timedelta(days=7))
    order = filters.get('ordering', 'due')
    if order == 'priority':
        queryset = queryset.annotate(priority_rank=Case(When(priority=Task.HIGH, then=Value(0)), When(priority=Task.MEDIUM, then=Value(1)), default=Value(2), output_field=IntegerField())).order_by('priority_rank', F('end_date').asc(nulls_last=True), 'id')
    elif order == 'newest':
        queryset = queryset.order_by('-date_created', '-id')
    elif order == 'name':
        queryset = queryset.order_by('name', 'id')
    else:
        queryset = queryset.order_by(F('end_date').asc(nulls_last=True), 'id')
    return queryset.select_related('project', 'column', 'in_charge').prefetch_related('assign', 'tags', 'dependencies')


def assigned_task_summary(queryset, now):
    return queryset.aggregate(
        total=Count('pk', distinct=True),
        pending=Count('pk', filter=Q(status=Task.CREATED), distinct=True),
        inProgress=Count('pk', filter=Q(status=Task.IN_PROGRESS), distinct=True),
        completed=Count('pk', filter=Q(status=Task.COMPLETED), distinct=True),
        overdue=Count('pk', filter=Q(end_date__lt=now) & ~Q(status=Task.COMPLETED), distinct=True),
    )
