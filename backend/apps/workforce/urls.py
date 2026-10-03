from rest_framework.routers import DefaultRouter

from .views import AttendanceViewSet, ProjectAssignmentViewSet, WorkerViewSet

router = DefaultRouter()
router.register("workers", WorkerViewSet, basename="worker")
router.register("assignments", ProjectAssignmentViewSet, basename="assignment")
router.register("attendance", AttendanceViewSet, basename="attendance")

urlpatterns = router.urls
