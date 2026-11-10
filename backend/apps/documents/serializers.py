from rest_framework import serializers

from apps.common.validators import validate_upload_size
from apps.common.serializers import TenantModelSerializer

from .models import Document


class DocumentSerializer(TenantModelSerializer):
    uploaded_by_name = serializers.CharField(
        source="uploaded_by.full_name", read_only=True, default=None
    )
    doc_type_display = serializers.CharField(source="get_doc_type_display", read_only=True)
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id", "project", "title", "doc_type", "doc_type_display", "file", "file_url",
            "size_bytes", "content_type", "uploaded_by", "uploaded_by_name", "created_at",
        ]
        read_only_fields = ["id", "size_bytes", "content_type", "uploaded_by",
                            "file_url", "created_at"]

    def get_file_url(self, obj):
        request = self.context.get("request")
        if obj.file and request is not None:
            return request.build_absolute_uri(obj.file.url)
        return obj.file.url if obj.file else None

    def validate_file(self, value):
        return validate_upload_size(value)
