from rest_framework.routers import DefaultRouter

from .views import PaymentCertificateViewSet

router = DefaultRouter()
router.register("certificates", PaymentCertificateViewSet, basename="payment-certificate")

urlpatterns = router.urls
