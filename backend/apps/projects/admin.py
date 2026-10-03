from django.contrib import admin

from .models import Milestone, Project, ProgressUpdate, Task


class TaskInline(admin.TabularInline):
    model = Task
    extra = 0


class MilestoneInline(admin.TabularInline):
    model = Milestone
    extra = 0


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "tenant", "status", "progress_percent", "start_date", "end_date"]
    list_filter = ["status", "tenant"]
    search_fields = ["code", "name", "location"]
    inlines = [TaskInline, MilestoneInline]


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ["title", "project", "status", "assignee", "completion_percent"]
    list_filter = ["status", "tenant"]
    search_fields = ["title"]


@admin.register(Milestone)
class MilestoneAdmin(admin.ModelAdmin):
    list_display = ["title", "project", "due_date", "status"]
    list_filter = ["status", "tenant"]


@admin.register(ProgressUpdate)
class ProgressUpdateAdmin(admin.ModelAdmin):
    list_display = ["project", "report_date", "percent_complete", "reported_by"]
    list_filter = ["tenant"]
