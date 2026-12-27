"""Recommendation engine API (SRS §4.10 dashboard panel, line 1027 project form)."""
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.projects.services import get_visible_project_or_raise

from . import ai, services, similarity
from .constants import ALL_TYPES, PHASE2_MIN_COMPLETED_PROJECTS, SEVERITIES
from .phase1 import RecommendationService
from .serializers import BudgetReferenceQuerySerializer, RecommendationQuerySerializer


class RecommendationsView(APIView):
    """Aggregate recommendation feed for the current tenant.

    ``?type=<budget|material|supplier|workforce|billing|ai>`` narrows to one
    domain; ``?project=<id>`` scopes the existing aggregate feed. The Phase 1
    contract requested by API clients uses ``?project_id=<id>`` and returns a
    bare JSON list containing material, budget and workforce alerts.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = RecommendationQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data

        project_id = params.get("project_id") or params.get("project")
        if project_id is not None:
            # Enforces the cross-tenant visibility rule before any rule reads it.
            get_visible_project_or_raise(request.user, project_id)

        if "project_id" in request.query_params:
            return Response(
                RecommendationService(
                    request.user,
                    project_id=project_id,
                ).generate(types={params["type"]} if params.get("type") else None)
            )

        results = services.recommendations_for(
            request.user, rec_type=params.get("type"), project=project_id,
            include_ai=params["include_ai"], limit=None,
            force_ai_refresh=params.get("refresh", False),
        )
        if params.get("severity"):
            results = [card for card in results if card["severity"] == params["severity"]]
        count = len(results)
        offset, limit = params["offset"], params["limit"]
        completed = similarity.historical_projects(request.user).count()
        ai_status = ai.last_ai_status(request.user) if params.get("type") == "ai" else None
        return Response({
            "results": results[offset:offset + limit],
            "count": count,
            "has_more": offset + limit < count,
            "phase": 2 if completed >= PHASE2_MIN_COMPLETED_PROJECTS else 1,
            "completed_projects": completed,
            "history_required": PHASE2_MIN_COMPLETED_PROJECTS,
            "generated_at": timezone.now().isoformat(),
            "ai_available": ai._active_provider() is not None,
            "ai_status": ai_status,
            "summary": {
                "by_type": {kind: sum(card["type"] == kind for card in results) for kind in ALL_TYPES},
                "by_severity": {level: sum(card["severity"] == level for card in results) for level in SEVERITIES},
            },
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
