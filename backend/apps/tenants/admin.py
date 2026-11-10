from django.contrib import admin

from .models import (
    ChapaTransaction,
    ConsultantProfile,
    SubscriptionPlan,
    Tenant,
    TenantSubscription,
)


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ["name", "tenant_type", "slug", "is_active", "created_at"]
    list_filter = ["tenant_type", "is_active"]
    search_fields = ["name", "slug", "contact_email"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(ConsultantProfile)
class ConsultantProfileAdmin(admin.ModelAdmin):
    list_display = [
        "tenant", "specialization", "years_of_experience", "license_number",
        "average_rating",
    ]
    search_fields = ["tenant__name", "specialization", "license_number"]
    list_filter = ["specialization"]


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "price_monthly", "max_projects", "max_users", "is_active"]
    list_filter = ["is_active"]


@admin.register(TenantSubscription)
class TenantSubscriptionAdmin(admin.ModelAdmin):
    list_display = ["tenant", "plan", "status", "provider", "current_period_end"]
    list_filter = ["status", "provider", "plan"]
    search_fields = ["tenant__name"]


@admin.register(ChapaTransaction)
class ChapaTransactionAdmin(admin.ModelAdmin):
    list_display = ["tx_ref", "tenant", "plan", "amount", "currency", "status", "created_at"]
    list_filter = ["status", "currency", "plan"]
    search_fields = ["tx_ref", "chapa_reference", "tenant__name"]
    # Payment records are an audit trail — readable, never editable by hand.
    readonly_fields = [f.name for f in ChapaTransaction._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
