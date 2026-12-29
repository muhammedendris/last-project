"""Authenticated access to uploaded files (SRS FREQ-10/FREQ-16)."""
from pathlib import PurePosixPath
from django.http import FileResponse, Http404
from django.db.models import Q
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated


class PrivateMediaView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, path):
        from apps.accounts.models import User
        from apps.common.enums import CLIENT_ROLES, TenantType
        from apps.documents.models import Document
        from apps.budget.services import visible_expenses_for
        from apps.bidding.models import Contract
        from apps.bidding.services import visible_bids_for, visible_proposals_for
        from apps.tenants.models import ConsultantProfile

        if ".." in PurePosixPath(path).parts or "\\" in path:
            raise Http404
        user = request.user
        sources = [(User.objects.filter(Q(pk=user.pk) | Q(tenant_id=user.tenant_id)), "avatar")]
        if user.tenant_id:
            sources += [
                (Document.all_objects.filter(tenant_id=user.tenant_id), "file"),
                (visible_expenses_for(user), "receipt"),
                (visible_bids_for(user), "boq_file"), (visible_bids_for(user), "spec_file"),
                (visible_bids_for(user), "drawing_file"),
                (visible_proposals_for(user), "supporting_doc"),
                (Contract.all_objects.filter(Q(tenant_id=user.tenant_id) | Q(winning_proposal__tenant_id=user.tenant_id) | Q(project__consultant_tenant_id=user.tenant_id)), "contract_file"),
            ]
        # Consultant credentials (CV, experience, license) are public to Clients
        # through the directory, and private to the owning Consultant tenant.
        if getattr(user, "is_super_admin", False) or getattr(user, "role", None) in CLIENT_ROLES:
            consultant_profiles = ConsultantProfile.objects.filter(
                tenant__tenant_type=TenantType.CONSULTANT,
                tenant__is_active=True,
            )
        elif user.tenant_id:
            consultant_profiles = ConsultantProfile.objects.filter(
                tenant_id=user.tenant_id,
                tenant__tenant_type=TenantType.CONSULTANT,
            )
        else:
            consultant_profiles = None
        if consultant_profiles is not None:
            sources += [
                (consultant_profiles, "cv_file"),
                (consultant_profiles, "experience_file"),
                (consultant_profiles, "license_file"),
            ]
        for queryset, field in sources:
            obj = queryset.filter(**{field: path}).first()
            if obj is None:
                continue
            file = getattr(obj, field)
            try:
                stream = file.open("rb")
            except (FileNotFoundError, OSError):
                raise Http404
            response = FileResponse(stream, as_attachment=field != "avatar", filename=PurePosixPath(path).name)
            response["Cache-Control"] = "private, no-store"
            response["X-Content-Type-Options"] = "nosniff"
            return response
        raise Http404
