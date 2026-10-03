from rest_framework.routers import DefaultRouter

from .views import (
    MilestoneViewSet,
    ProgressUpdateViewSet,
    ProjectViewSet,
    TaskViewSet,
)

router = DefaultRouter()
router.register("tasks", TaskViewSet, basename="task")
router.register("milestones", MilestoneViewSet, basename="milestone")
router.register("progress", ProgressUpdateViewSet, basename="progress")
router.register("", ProjectViewSet, basename="project")

urlpatterns = router.urls
