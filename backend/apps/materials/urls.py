from rest_framework.routers import DefaultRouter

from .views import MaterialMovementViewSet, MaterialViewSet

router = DefaultRouter()
router.register("movements", MaterialMovementViewSet, basename="material-movement")
router.register("", MaterialViewSet, basename="material")

urlpatterns = router.urls
