"""Cross-tenant organisation directory, mounted at ``/api/v1/consultants/``.

Kept out of ``urls.py`` because it is mounted at the API root rather than under
``tenants/``: the directory is a *lookup of other organisations*, not part of
managing your own, and the two have opposite scoping rules.
"""
from rest_framework.routers import DefaultRouter

from .views import ConsultantDirectoryViewSet

router = DefaultRouter()
router.register("", ConsultantDirectoryViewSet, basename="consultant")

urlpatterns = router.urls
