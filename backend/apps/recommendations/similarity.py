"""
Phase 2 of the recommendation engine — similarity / nearest-neighbour search
over historical projects (SRS §6.3, §6.2 line 1106).

The SRS specifies two regimes: "a cold-start regime using rule-based heuristics
during the early months of operation, and a data-driven regime using
collaborative-filtering / nearest-neighbor approaches once enough projects are
in the system", the threshold being "at least 50 completed projects".

This module implements the data-driven regime. It is deliberately dependency-free
(no numpy / scikit-learn): the candidate set is one tenant's completed projects,
so a weighted distance in Python is both fast enough and far easier to audit —
which matters for a figure a Client is going to budget against.

``phase2_active()`` is the gate. Below the threshold callers fall back to the
Phase 1 heuristics in ``services.py`` rather than extrapolating from noise.
"""
from apps.projects.constants import ProjectStatus
from apps.projects.services import visible_projects_for

from .constants import (
    PHASE2_MIN_COMPLETED_PROJECTS,
    SIMILARITY_MIN_SCORE,
    SIMILARITY_TOP_K,
    SIMILARITY_WEIGHTS,
)

# Statuses that count as "history" — a project must be finished before its
# outturn budget is evidence of anything.
HISTORICAL_STATUSES = [ProjectStatus.COMPLETED, ProjectStatus.CLOSED]


def historical_projects(user):
    """Completed/closed projects visible to ``user``, as the candidate pool.

    Built from ``visible_projects_for`` so tenant scoping and the cross-tenant
    collaboration rules (owner / contractor / consultant) are inherited rather
    than reimplemented here.
    """
    if not getattr(user, "tenant_id", None):
        return visible_projects_for(user).none()
    return visible_projects_for(user).filter(status__in=HISTORICAL_STATUSES)


def phase2_active(user):
    """True when enough history has accumulated for similarity search (SRS §6.3)."""
    return historical_projects(user).count() >= PHASE2_MIN_COMPLETED_PROJECTS


def _duration_days(start_date, end_date):
    if not start_date or not end_date:
        return None
    return max((end_date - start_date).days, 0)


def project_features(project):
    """Feature vector for a persisted ``Project``."""
    return {
        "budget": float(project.budget_total) if project.budget_total is not None else None,
        "duration": _duration_days(project.start_date, project.end_date),
        "location": (project.location or "").strip().lower(),
        "scope": project.tasks.count() + project.milestones.count(),
    }


def draft_features(*, budget=None, start_date=None, end_date=None, location="", scope=None):
    """Feature vector for a project that does not exist yet.

    Lets the project-creation form (SRS line 1027) be scored against history
    before anything is saved.
    """
    return {
        "budget": float(budget) if budget is not None else None,
        "duration": _duration_days(start_date, end_date),
        "location": (location or "").strip().lower(),
        "scope": scope,
    }


def _numeric_closeness(a, b):
    """Map two magnitudes onto 0..1, where 1 is identical.

    Uses relative difference against the larger value so the measure is
    scale-free — a 200k/220k pair scores the same as 2M/2.2M.
    """
    if a is None or b is None:
        return None
    a, b = abs(float(a)), abs(float(b))
    largest = max(a, b)
    if largest == 0:
        return 1.0
    return 1.0 - min(abs(a - b) / largest, 1.0)


def similarity_score(left, right):
    """Weighted similarity of two feature vectors in 0..1.

    Features missing on either side are dropped and the remaining weights are
    renormalised, so a project with no recorded budget still scores on duration
    and location instead of being penalised for the gap.
    """
    total_weight = 0.0
    accumulated = 0.0

    for key in ("budget", "duration", "scope"):
        closeness = _numeric_closeness(left.get(key), right.get(key))
        if closeness is None:
            continue
        weight = SIMILARITY_WEIGHTS[key]
        accumulated += closeness * weight
        total_weight += weight

    left_location, right_location = left.get("location"), right.get("location")
    if left_location and right_location:
        weight = SIMILARITY_WEIGHTS["location"]
        accumulated += (1.0 if left_location == right_location else 0.0) * weight
        total_weight += weight

    if total_weight == 0:
        return 0.0
    return accumulated / total_weight


def similar_projects(user, *, budget=None, start_date=None, end_date=None, location="",
                     exclude_id=None, k=SIMILARITY_TOP_K):
    """Return ``[(project, score), ...]`` — the k nearest historical projects.

    Ordered most-similar first and filtered to ``SIMILARITY_MIN_SCORE`` so a
    weak match never masquerades as a comparable.
    """
    target = draft_features(
        budget=budget, start_date=start_date, end_date=end_date, location=location
    )

    candidates = historical_projects(user).filter(budget_total__gt=0).prefetch_related("tasks", "milestones").order_by("id")
    if exclude_id is not None:
        candidates = candidates.exclude(pk=exclude_id)

    scored = []
    for candidate in candidates:
        score = similarity_score(target, project_features(candidate))
        if score >= SIMILARITY_MIN_SCORE:
            scored.append((candidate, score))

    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:k]


def comparable_budget(user, *, budget=None, start_date=None, end_date=None, location="",
                      exclude_id=None):
    """Similarity-weighted reference budget drawn from comparable projects.

    Returns ``None`` when no comparable carries a budget. The estimate weights
    each neighbour by its similarity, so a near-identical project moves the
    figure more than a loose match.
    """
    neighbours = similar_projects(
        user, budget=budget, start_date=start_date, end_date=end_date,
        location=location, exclude_id=exclude_id,
    )
    weighted_sum = 0.0
    weight_total = 0.0
    used = []
    for project, score in neighbours:
        if project.budget_total is None:
            continue
        weighted_sum += float(project.budget_total) * score
        weight_total += score
        used.append((project, score))

    if not used or weight_total == 0:
        return None

    return {
        "estimate": weighted_sum / weight_total,
        "sample_size": len(used),
        "top_score": used[0][1],
        "projects": [
            {
                "id": project.id,
                "name": project.name,
                "budget_total": float(project.budget_total),
                "similarity": round(score, 3),
            }
            for project, score in used
        ],
    }
