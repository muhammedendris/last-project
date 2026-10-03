from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["title", "level", "recipient", "is_read", "tenant", "created_at"]
    list_filter = ["level", "is_read", "tenant"]
    search_fields = ["title", "message"]
