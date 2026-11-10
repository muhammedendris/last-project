"""Reporting & analytics API endpoints (FREQ-9)."""
from django.http import HttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .exports import build_report, render_pdf, render_xlsx
from .serializers import ReportExportSerializer, ReportFilterSerializer


class FilteredReportView(APIView):
    """Validate the shared project/date filters before running a report."""

    permission_classes = [IsAuthenticated]
    report_service = None

    def get(self, request):
        serializer = ReportFilterSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response(self.report_service(request.user, serializer.validated_data))


class DashboardView(APIView):
    """KPI tiles + chart data for the main dashboard."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(services.dashboard_kpis(request.user))


class ProjectProgressReportView(FilteredReportView):
    report_service = staticmethod(services.project_progress_report)


class BudgetVarianceReportView(FilteredReportView):
    report_service = staticmethod(services.budget_variance_report)


class MaterialStockReportView(FilteredReportView):
    report_service = staticmethod(services.material_stock_report)


class WorkforceAttendanceReportView(FilteredReportView):
    report_service = staticmethod(services.workforce_attendance_report)


class ProjectPerformanceReportView(FilteredReportView):
    report_service = staticmethod(services.project_performance_report)


class ReportExportView(APIView):
    """Download any generated report as Excel or PDF (UC-06)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = ReportExportSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        report_type = data.pop("report_type")
        output_format = data.pop("export_format")
        title, columns, rows = build_report(request.user, report_type, data)

        if output_format == "pdf":
            content = render_pdf(title, columns, rows)
            content_type = "application/pdf"
        else:
            content = render_xlsx(title, columns, rows)
            content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = (
            f'attachment; filename="{report_type}.{output_format}"'
        )
        return response
