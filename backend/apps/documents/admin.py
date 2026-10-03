from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ["title", "doc_type", "project", "size_bytes", "uploaded_by", "tenant"]
    list_filter = ["doc_type", "tenant"]
    search_fields = ["title"]
