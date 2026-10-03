"""Reusable validators shared across serializers."""
from django.conf import settings
from rest_framework import serializers


def validate_upload_size(file_obj):
    """Reject uploads larger than the configured maximum (SRS §4.13.1)."""
    max_bytes = getattr(settings, "MAX_UPLOAD_SIZE_BYTES", 10 * 1024 * 1024)
    if file_obj.size > max_bytes:
        mb = max_bytes / (1024 * 1024)
        raise serializers.ValidationError(
            f"File too large. Maximum allowed size is {mb:.0f} MB."
        )
    return file_obj


def validate_non_negative_amount(value):
    """Amounts must be >= 0 with at most two decimal places (SRS §4.13.1)."""
    if value is None:
        return value
    if value < 0:
        raise serializers.ValidationError("Amount must be zero or positive.")
    if value.as_tuple().exponent < -2:
        raise serializers.ValidationError("Amount may have at most two decimal places.")
    return value
