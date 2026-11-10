"""Keep every Consultant tenant discoverable through a profile record."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.common.enums import TenantType

from .models import ConsultantProfile, Tenant


@receiver(post_save, sender=Tenant)
def ensure_consultant_profile(sender, instance, **kwargs):
    if instance.tenant_type == TenantType.CONSULTANT:
        ConsultantProfile.objects.get_or_create(tenant=instance)
