from rest_framework.routers import DefaultRouter

from .views import BudgetCategoryViewSet, BudgetPlanViewSet, ExpenseViewSet

router = DefaultRouter()
router.register("plans", BudgetPlanViewSet, basename="budget-plan")
router.register("categories", BudgetCategoryViewSet, basename="budget-category")
router.register("expenses", ExpenseViewSet, basename="expense")

urlpatterns = router.urls
