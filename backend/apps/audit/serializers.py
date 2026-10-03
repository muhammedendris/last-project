from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True, default=None)
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id", "action", "action_display", "entity", "entity_id",
            "actor", "actor_name", "details", "ip_address", "created_at",
        ]
        read_only_fields = fields
