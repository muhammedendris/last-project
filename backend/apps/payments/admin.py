from django.contrib import admin

from .models import PaymentCertificate


@admin.register(PaymentCertificate)
class PaymentCertificateAdmin(admin.ModelAdmin):
    list_display = ["certificate_number", "project", "status", "claimed_amount",
                    "approved_amount", "requested_by", "verified_by", "paid_by"]
    list_filter = ["status", "tenant"]
    search_fields = ["certificate_number"]
    readonly_fields = ["certificate_number", "verified_at", "paid_at"]
