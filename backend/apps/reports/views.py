"""Reporting & analytics API endpoints (FREQ-9)."""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services


class DashboardView(APIView):
    """KPI tiles + chart data for the main dashboard."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(services.dashboard_kpis(request.user))


class ProjectProgressReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(services.project_progress_report(request.user))


class BudgetVarianceReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(services.budget_variance_report(request.user))


class MaterialStockReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(services.material_stock_report(request.user))
