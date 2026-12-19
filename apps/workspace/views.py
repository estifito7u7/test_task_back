from datetime import timedelta

from django.db.models import Count, Min, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.projects.models import Project
from apps.comments.models import Comment
from apps.task.models import Task, TaskChange
from apps.task.pagination import MyTasksPagination
from apps.task.selectors import assigned_task_summary, assigned_tasks, filter_assigned_tasks
from apps.task.serializers import MyTaskFiltersSerializer, MyTaskSerializer


class WorkspaceTasksView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        filters = MyTaskFiltersSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        now = timezone.now()
        base = assigned_tasks(request.user)
        summary = assigned_task_summary(base, now)
        projects = list(base.order_by('project__name', 'project_id')
                        .values('project_id', 'project__name').distinct())
        queryset = filter_assigned_tasks(base, filters.validated_data, now)
        paginator = MyTasksPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = MyTaskSerializer(page, many=True, context={'request': request, 'now': now})
        response = paginator.get_paginated_response(serializer.data)
        response.data['summary'] = summary
        response.data['projects'] = [
            {'id': item['project_id'], 'name': item['project__name']} for item in projects
        ]
        return response


class WorkspaceProjectsView(ListAPIView):
    permission_classes = [IsAuthenticated]

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        projects = page if page is not None else queryset
        now = timezone.now()
        results = []
        for project in projects:
            total = project.total_tasks
            completed = project.completed_tasks
            overdue = project.overdue_tasks
            due_soon = project.due_soon_tasks
            project_overdue = bool(project.end_date and project.end_date < now)
            project_due_soon = bool(project.end_date and now <= project.end_date <= now + timedelta(days=7))
            attention = 'overdue' if overdue or project_overdue else 'upcoming' if due_soon or project_due_soon else 'on_track'
            results.append({
                'id': project.id,
                'name': project.name,
                'description': project.description,
                'priority': project.priority,
                'active': project.active,
                'endDate': project.end_date,
                'teamSize': project.team_size,
                'totalTasks': total,
                'completedTasks': completed,
                'overdueTasks': overdue,
                'dueSoonTasks': due_soon,
                'nextDueDate': project.next_due_date,
                'progress': round(completed * 100 / total) if total else 0,
                'attention': attention,
            })
        if page is not None:
            return self.get_paginated_response(results)
        return Response(results)

    def get_queryset(self):
        queryset = Project.objects.filter(in_charge=self.request.user).distinct()
        search = self.request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(Q(name__icontains=search) | Q(description__icontains=search))
        active = self.request.query_params.get('active')
        if active in ('true', 'false'):
            queryset = queryset.filter(active=(active == 'true'))
        now = timezone.now()
        open_tasks = Q(tasks__active=True) & ~Q(tasks__status=Task.COMPLETED)
        queryset = queryset.annotate(
            team_size=Count('assign', distinct=True),
            total_tasks=Count('tasks', filter=Q(tasks__active=True), distinct=True),
            completed_tasks=Count('tasks', filter=Q(tasks__active=True, tasks__status=Task.COMPLETED), distinct=True),
            overdue_tasks=Count('tasks', filter=open_tasks & Q(tasks__end_date__lt=now), distinct=True),
            due_soon_tasks=Count('tasks', filter=open_tasks & Q(tasks__end_date__gte=now, tasks__end_date__lte=now + timedelta(days=7)), distinct=True),
            next_due_date=Min('tasks__end_date', filter=open_tasks & Q(tasks__end_date__gte=now)),
        )
        attention = self.request.query_params.get('attention')
        if attention == 'overdue':
            queryset = queryset.filter(Q(overdue_tasks__gt=0) | Q(end_date__lt=now))
        elif attention == 'upcoming':
            queryset = queryset.filter(
                Q(overdue_tasks=0) & (Q(end_date__isnull=True) | Q(end_date__gte=now))
                & (Q(due_soon_tasks__gt=0) | Q(end_date__gte=now, end_date__lte=now + timedelta(days=7)))
            )
        return queryset.order_by('-overdue_tasks', '-due_soon_tasks', '-id')


class WorkspaceProjectDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        project = get_object_or_404(
            Project.objects.filter(in_charge=request.user).select_related('in_charge').prefetch_related('assign'),
            pk=project_id,
        )
        now = timezone.now()
        tasks = Task.objects.filter(project=project, active=True)
        summary = tasks.aggregate(
            total=Count('id'),
            completed=Count('id', filter=Q(status=Task.COMPLETED)),
            overdue=Count('id', filter=Q(end_date__lt=now) & ~Q(status=Task.COMPLETED)),
            upcoming=Count('id', filter=Q(end_date__gte=now, end_date__lte=now + timedelta(days=7)) & ~Q(status=Task.COMPLETED)),
            next_due_date=Min('end_date', filter=Q(end_date__gte=now) & ~Q(status=Task.COMPLETED)),
        )
        members = list(project.assign.all())
        if project.in_charge and all(member.pk != project.in_charge_id for member in members):
            members.append(project.in_charge)
        members.sort(key=lambda user: (user.pk != project.in_charge_id, user.first_name.lower(), user.last_name.lower()))
        member_ids = [member.pk for member in members]
        assignments = {
            row['assign']: row for row in tasks.filter(assign__in=member_ids).values('assign').annotate(
                total=Count('id', distinct=True),
                completed=Count('id', filter=Q(status=Task.COMPLETED), distinct=True),
            )
        }
        participants = []
        for member in members:
            assigned = assignments.get(member.pk, {'total': 0, 'completed': 0})
            last_seen = member.last_seen_at or member.last_login
            participants.append({
                'id': member.pk,
                'name': f'{member.first_name} {member.last_name}'.strip() or member.email,
                'email': member.email,
                'photo': request.build_absolute_uri(member.photo.url) if member.photo else None,
                'role': 'Responsable' if member.pk == project.in_charge_id else 'Participante',
                'assignedTasks': assigned['total'],
                'completedTasks': assigned['completed'],
                'lastSeenAt': last_seen,
                'lastSeenSource': 'activity' if member.last_seen_at else 'login' if member.last_login else None,
            })

        action_names = {
            'create': 'Tarea creada',
            'edit': 'Tarea actualizada',
            'move': 'Tarea movida',
            'move_project': 'Tarea movida de proyecto',
            'duplicate': 'Tarea duplicada',
            'toggle_evidence': 'Evidencia actualizada',
        }
        changes = TaskChange.objects.filter(task__project=project).select_related('task').order_by('-timestamp', '-id')[:8]
        comments = Comment.objects.filter(evidence__task__project=project).select_related(
            'user', 'evidence__task'
        ).order_by('-created_at', '-id')[:8]
        activity = [
            {
                'id': f'task-{change.pk}',
                'kind': 'task',
                'label': action_names.get(change.change_type, 'Movimiento de tarea'),
                'detail': change.task.name,
                'actor': None,
                'occurredAt': change.timestamp,
            }
            for change in changes
        ]
        activity.extend({
            'id': f'comment-{comment.pk}',
            'kind': 'comment',
            'label': 'Comentario añadido',
            'detail': comment.evidence.task.name if comment.evidence.task else 'Proyecto',
            'actor': f'{comment.user.first_name} {comment.user.last_name}'.strip() or comment.user.email,
            'occurredAt': comment.created_at,
        } for comment in comments)
        activity.sort(key=lambda item: item['occurredAt'], reverse=True)

        return Response({
            'project': {
                'id': project.pk,
                'name': project.name,
                'description': project.description,
                'priority': project.priority,
                'startDate': project.start_date,
                'endDate': project.end_date,
                'updatedAt': project.updated_at,
                'totalTasks': summary['total'],
                'completedTasks': summary['completed'],
                'overdueTasks': summary['overdue'],
                'upcomingTasks': summary['upcoming'],
                'nextDueDate': summary['next_due_date'],
                'progress': round(summary['completed'] * 100 / summary['total']) if summary['total'] else 0,
            },
            'participants': participants,
            'activity': activity[:8],
        })
