from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    is_read = serializers.BooleanField(source="read_for_user", read_only=True)
    read_at = serializers.DateTimeField(source="user_read_at", read_only=True)
    class Meta:
        model = Notification
        fields = ["id", "title", "message", "level", "link", "is_read", "read_at", "created_at"]
        read_only_fields = fields
