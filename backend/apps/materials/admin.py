from django.contrib import admin

from .models import Material, MaterialMovement


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ["name", "unit", "balance", "min_threshold", "unit_price", "tenant"]
    list_filter = ["tenant"]
    search_fields = ["name"]


@admin.register(MaterialMovement)
class MaterialMovementAdmin(admin.ModelAdmin):
    list_display = ["material", "movement_type", "quantity", "project", "recorded_by", "created_at"]
    list_filter = ["movement_type", "tenant"]
