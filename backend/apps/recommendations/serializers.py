"""
Query-parameter validation for the recommendation API.

Validating here means a malformed ``?budget=abc`` returns the project's standard
error envelope (``apps.common.exceptions``) with a 400, instead of raising deep
inside a rule and surfacing as a 500.
"""
from decimal import Decimal

from rest_framework import serializers

from .constants import ALL_TYPES, MAX_CARDS, SEVERITIES


class RecommendationQuerySerializer(serializers.Serializer):
    """Filters for the aggregate feed and the simple Phase 1 API."""

    type = serializers.ChoiceField(choices=ALL_TYPES, required=False, allow_blank=True)
    project = serializers.IntegerField(required=False, min_value=1)
    project_id = serializers.IntegerField(required=False, min_value=1)
    severity = serializers.ChoiceField(choices=SEVERITIES, required=False)
    include_ai = serializers.BooleanField(default=True)
    refresh = serializers.BooleanField(default=False)
    limit = serializers.IntegerField(default=MAX_CARDS, min_value=1, max_value=100)
    offset = serializers.IntegerField(default=0, min_value=0)

    def validate_type(self, value):
        return value or None

    def validate(self, attrs):
        project = attrs.get("project")
        project_id = attrs.get("project_id")
        if project is not None and project_id is not None and project != project_id:
            raise serializers.ValidationError(
                {"project_id": "Use either project or project_id, not conflicting values."}
            )
        return attrs


class BudgetReferenceQuerySerializer(serializers.Serializer):
    """Context for the project-creation reference-budget card (SRS line 1027).

    Every field is optional: with none supplied the endpoint answers with the
    tenant-wide reference figure, which is what an empty form should show.
    """

    budget = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, min_value=Decimal("0")
    )
    location = serializers.CharField(required=False, allow_blank=True, max_length=200)
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)
    exclude_project = serializers.IntegerField(required=False, min_value=1)

    def validate(self, attrs):
        start, end = attrs.get("start_date"), attrs.get("end_date")
        if start and end and end < start:
            raise serializers.ValidationError(
                {"end_date": "End date must fall on or after the start date."}
            )
        return attrs
