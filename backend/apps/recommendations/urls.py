from django.urls import path

from .views import BudgetReferenceView, RecommendationsView

urlpatterns = [
    # Specific routes first; the root feed registers last (project convention).
    path("budget-reference/", BudgetReferenceView.as_view(), name="budget-reference"),
    path("", RecommendationsView.as_view(), name="recommendations"),
]
