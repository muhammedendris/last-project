from django.contrib import admin

from .models import Attendance, ProjectAssignment, Worker


@admin.register(Worker)
class WorkerAdmin(admin.ModelAdmin):
    list_display = ["full_name", "skill", "phone", "is_active", "tenant"]
    list_filter = ["is_active", "tenant"]
    search_fields = ["full_name", "skill"]


@admin.register(ProjectAssignment)
class ProjectAssignmentAdmin(admin.ModelAdmin):
    list_display = ["worker", "project", "assigned_date", "is_active"]
    list_filter = ["is_active", "tenant"]


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ["worker", "project", "date", "status"]
    list_filter = ["status", "date", "tenant"]
