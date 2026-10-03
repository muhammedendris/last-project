from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import ChapaCallbackView, SubscriptionPlanViewSet, TenantViewSet

router = DefaultRouter()
router.register("plans", SubscriptionPlanViewSet, basename="plan")
router.register("", TenantViewSet, basename="tenant")

# The Chapa callback is listed ahead of the router so it is not swallowed by
# the tenant detail route registered under the "" prefix.
urlpatterns = [
    path("chapa/callback/", ChapaCallbackView.as_view(), name="chapa-callback"),
] + router.urls
