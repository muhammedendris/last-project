"""Recommendation engine API (SRS §4.10 dashboard panel, line 1027 project form)."""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.projects.services import get_visible_project_or_raise

from . import services, similarity
from .serializers import BudgetReferenceQuerySerializer, RecommendationQuerySerializer


class RecommendationsView(APIView):
    """Aggregate recommendation feed for the current tenant.

    ``?type=<budget|material|supplier|workforce|billing|ai>`` narrows to one
    domain; ``?project=<id>`` scopes the project-aware rules to a single project.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = RecommendationQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data

        project_id = params.get("project")
        if project_id is not None:
            # Enforces the cross-tenant visibility rule before any rule reads it.
            get_visible_project_or_raise(request.user, project_id)

        results = services.recommendations_for(
            request.user, rec_type=params.get("type"), project=project_id
        )
        return Response({
            "results": results,
            "count": len(results),
            "phase": 2 if similarity.phase2_active(request.user) else 1,
        })


class BudgetReferenceView(APIView):
    """Reference budget for a project being drafted (SRS line 1027).

    Answers the project-creation form as the budget is typed: returns the
    comparable figure and, when a proposed ``budget`` is supplied, whether it
    sits inside the expected band.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = BudgetReferenceQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data

        exclude_project = params.get("exclude_project")
        if exclude_project is not None:
            get_visible_project_or_raise(request.user, exclude_project)

        card = services.budget_reference(
            request.user,
            budget=params.get("budget"),
            location=params.get("location", ""),
            start_date=params.get("start_date"),
            end_date=params.get("end_date"),
            exclude_project=exclude_project,
        )
        return Response({
            "result": card,
            "phase": 2 if similarity.phase2_active(request.user) else 1,
        })
