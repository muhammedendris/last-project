"""In-app notification feed API (FREQ-13)."""
from django.db.models import Q
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.pagination import DefaultPagination

from .models import Notification
from .serializers import NotificationSerializer


class NotificationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                          viewsets.GenericViewSet):
    """List the current user's notifications (personal + tenant broadcasts)."""

    serializer_class = NotificationSerializer
    pagination_class = DefaultPagination
    filterset_fields = ["is_read", "level"]
    # Marking one's own feed as read is self-service, so it stays available to
    # the view-only Client role (see common.permissions.ReadOnlyRoleGuard).
    read_only_exempt_actions = {"mark_read", "mark_all_read"}

    def get_queryset(self):
        user = self.request.user
        return Notification.objects.filter(
            Q(tenant_id=user.tenant_id) & (Q(recipient=user) | Q(recipient__isnull=True))
        )

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        count = self.get_queryset().filter(is_read=False).count()
        return Response({"unread": count})

    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(update_fields=["is_read", "read_at", "updated_at"])
        return Response(NotificationSerializer(notification).data)

    @action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request):
        updated = self.get_queryset().filter(is_read=False).update(
            is_read=True, read_at=timezone.now()
        )
        return Response({"updated": updated})
