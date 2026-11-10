"""In-app notification feed API (FREQ-13)."""
from django.db.models import BooleanField, Case, Exists, OuterRef, Q, Subquery, Value, When
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.pagination import DefaultPagination

from .models import Notification, NotificationRead
from .services import remind_milestones
from .serializers import NotificationSerializer


class NotificationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                          viewsets.GenericViewSet):
    """List the current user's notifications (personal + tenant broadcasts)."""

    serializer_class = NotificationSerializer
    pagination_class = DefaultPagination
    filterset_fields = ["level"]
    # Marking one's own feed as read is self-service, so it stays available to
    # the view-only Client role (see common.permissions.ReadOnlyRoleGuard).
    read_only_exempt_actions = {"mark_read", "mark_all_read"}

    def get_queryset(self):
        user = self.request.user
        if user.tenant_id:
            remind_milestones(user.tenant_id)
        receipts = NotificationRead.objects.filter(notification_id=OuterRef("pk"), user=user)
        qs = Notification.objects.filter(
            Q(tenant_id=user.tenant_id) & (Q(recipient=user) | Q(recipient__isnull=True))
        ).annotate(
            read_for_user=Case(When(recipient=user, is_read=True, then=Value(True)),
                               default=Exists(receipts), output_field=BooleanField()),
            user_read_at=Subquery(receipts.values("read_at")[:1]),
        )
        requested = self.request.query_params.get("is_read")
        if requested in {"true", "false"}:
            qs = qs.filter(read_for_user=requested == "true")
        return qs

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        count = self.get_queryset().filter(read_for_user=False).count()
        return Response({"unread": count})

    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        NotificationRead.objects.get_or_create(notification=notification, user=request.user,
                                                defaults={"tenant_id": request.user.tenant_id})
        return Response(self.get_serializer(self.get_queryset().get(pk=notification.pk)).data)

    @action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request):
        unread = list(self.get_queryset().filter(read_for_user=False).values_list("id", flat=True))
        NotificationRead.objects.bulk_create([
            NotificationRead(tenant_id=request.user.tenant_id, notification_id=pk, user=request.user)
            for pk in unread
        ], ignore_conflicts=True)
        return Response({"updated": len(unread)})
