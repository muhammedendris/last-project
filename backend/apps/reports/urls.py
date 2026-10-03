from django.urls import path

from .views import (
    BudgetVarianceReportView,
    DashboardView,
    MaterialStockReportView,
    ProjectProgressReportView,
)

urlpatterns = [
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("project-progress/", ProjectProgressReportView.as_view(), name="project-progress"),
    path("budget-variance/", BudgetVarianceReportView.as_view(), name="budget-variance"),
    path("material-stock/", MaterialStockReportView.as_view(), name="material-stock"),
]
