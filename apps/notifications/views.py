from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Notification
from .serializers import NotificationSerializer
from .utils import broadcast_notification_state


class NotificationListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        queryset = Notification.objects.filter(recipient=request.user).select_related('actor', 'target_content_type')
        try:
            page = max(1, int(request.query_params.get('page', 1)))
        except (TypeError, ValueError):
            page = 1
        return Response({
            'results': NotificationSerializer(queryset[(page - 1) * 30:page * 30], many=True).data,
            'count': queryset.count(),
            'unread_count': queryset.filter(unread=True).count(),
            'page': page,
        })


class NotificationReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        updated = Notification.objects.filter(pk=pk, recipient=request.user, unread=True).update(unread=False)
        if not updated and not Notification.objects.filter(pk=pk, recipient=request.user).exists():
            return Response(status=status.HTTP_404_NOT_FOUND)
        unread_count = Notification.objects.filter(recipient=request.user, unread=True).count()
        if updated:
            broadcast_notification_state(request.user.pk, {
                'type': 'notification_read',
                'notification_id': pk,
                'unread_count': unread_count,
            })
        return Response({'unread_count': unread_count})


class NotificationReadAllView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        updated = Notification.objects.filter(recipient=request.user, unread=True).update(unread=False)
        if updated:
            broadcast_notification_state(request.user.pk, {
                'type': 'notifications_read',
                'unread_count': 0,
            })
        return Response({'unread_count': 0})
