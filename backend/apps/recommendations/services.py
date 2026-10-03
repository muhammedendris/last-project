"""
Recommendation engine (SRS §3.2 line 590, §4.10, §6.3).

The SRS asks for an engine covering four domains — **budgets, materials,
suppliers and workforce allocations** — delivered in two phases:

* **Phase 1 (cold start)** — rule-based heuristics that work with no history:
  material reorder thresholds, supplier suggestions by historical price,
  warning-on-overspend, workforce balance, and subscription quota nudges.
* **Phase 2 (data driven)** — similarity / nearest-neighbour estimates once at
  least 50 completed projects have accumulated. Implemented in
  ``similarity.py``; it activates automatically and falls back to Phase 1 below
  the threshold, so callers never have to know which regime is running.

Separately, ``ai.py`` adds an *optional* LLM commentary layer. It is additive
and never on the critical path — see that module.

Every rule returns a card via ``_rec()``; the SPA renders them generically.
"""
from datetime import timedelta

from django.db.models import Avg, Count, F, Q
from django.utils import timezone

from apps.materials.models import Material, MaterialMovement, MovementType
from apps.tenants.services import get_usage

from . import ai, similarity
from .constants import (
    BUDGET_VARIANCE_BAND,
    DEFAULT_OVERSPEND_ALERT_PERCENT,
    MAX_CARDS,
    QUOTA_NUDGE_RATIO,
    REORDER_TARGET_MULTIPLIER,
    SUPPLIER_MAX_CARDS,
    SUPPLIER_MIN_PURCHASES,
    SUPPLIER_MIN_SAVING,
    UTILIZATION_FLOOR,
    UTILIZATION_WINDOW_DAYS,
    RecommendationType,
)


def _rec(rec_type, title, message, severity="info", link="", data=None):
    """Build a recommendation card.

    ``data`` carries the structured figures behind the prose so the SPA can
    render a chart or a comparison table without re-deriving them.
    """
    card = {"type": rec_type, "title": title, "message": message,
            "severity": severity, "link": link}
    if data:
        card["data"] = data
    return card


# --------------------------------------------------------------------------
# Budgets (SRS line 590 "Budgets", line 1027 project-creation card)
# --------------------------------------------------------------------------


def budget_reference(user, *, budget=None, location="", start_date=None, end_date=None,
                     exclude_project=None):
    """Suggest a reference budget from comparable past projects.

    Phase 2 when enough history exists: a similarity-weighted estimate over the
    nearest neighbours. Phase 1 otherwise: a plain average across the tenant's
    completed projects. When ``budget`` is supplied (the project-creation form)
    the proposed figure is also checked against the comparable set and flagged
    if it falls outside ``BUDGET_VARIANCE_BAND``.
    """
    phase2 = similarity.phase2_active(user)
    comparable = None

    if phase2:
        comparable = similarity.comparable_budget(
            user, budget=budget, start_date=start_date, end_date=end_date,
            location=location, exclude_id=exclude_project,
        )

    if comparable:
        estimate = comparable["estimate"]
        sample_size = comparable["sample_size"]
        basis = f"{sample_size} similar past project(s)"
        data = {
            "estimate": round(estimate, 2),
            "sample_size": sample_size,
            "phase": 2,
            "comparables": comparable["projects"],
        }
    else:
        history = similarity.historical_projects(user)
        if exclude_project is not None:
            history = history.exclude(pk=exclude_project)
        aggregate = history.aggregate(avg=Avg("budget_total"), n=Count("id"))
        estimate = aggregate["avg"]
        if estimate is None:
            return None
        estimate = float(estimate)
        sample_size = aggregate["n"]
        basis = f"{sample_size} completed project(s)"
        data = {
            "estimate": round(estimate, 2),
            "sample_size": sample_size,
            "phase": 1,
            "comparables": [],
        }

    # No proposed figure to critique — this is the dashboard's informational card.
    if budget is None:
        return _rec(
            RecommendationType.BUDGET,
            "Reference budget",
            f"Based on {basis}, a typical budget is around {estimate:,.0f} ETB.",
            link="/projects",
            data=data,
        )

    proposed = float(budget)
    data["proposed"] = round(proposed, 2)
    if estimate <= 0:
        return None

    delta = (proposed - estimate) / estimate
    data["variance"] = round(delta, 4)

    if delta > BUDGET_VARIANCE_BAND:
        return _rec(
            RecommendationType.BUDGET,
            "Budget above comparable projects",
            f"{proposed:,.0f} ETB is {delta:.0%} above the {estimate:,.0f} ETB "
            f"typical of {basis}. Re-check the quantities before committing.",
            severity="warning",
            link="/projects",
            data=data,
        )
    if delta < -BUDGET_VARIANCE_BAND:
        return _rec(
            RecommendationType.BUDGET,
            "Budget below comparable projects",
            f"{proposed:,.0f} ETB is {abs(delta):.0%} below the {estimate:,.0f} ETB "
            f"typical of {basis}. Under-budgeting is a common cause of overruns.",
            severity="warning",
            link="/projects",
            data=data,
        )
    return _rec(
        RecommendationType.BUDGET,
        "Budget in line with history",
        f"{proposed:,.0f} ETB sits within {BUDGET_VARIANCE_BAND:.0%} of the "
        f"{estimate:,.0f} ETB typical of {basis}.",
        link="/projects",
        data=data,
    )


def overspend_warning(user, project=None):
    """Warn when a project's spend approaches or exceeds its budget plan.

    SRS §6.3 lists "warning-on-overspend" as a Phase 1 rule. Each ``BudgetPlan``
    carries its own ``alert_threshold_percent`` (FREQ-6), which this honours.
    """
    from apps.budget.models import BudgetPlan

    plans = BudgetPlan.objects.select_related("project")
    if project is not None:
        plans = plans.filter(project_id=project)

    cards = []
    for plan in plans:
        if not plan.total_amount:
            continue
        spent = float(plan.total_spent or 0)
        total = float(plan.total_amount)
        if total <= 0:
            continue
        consumed = spent / total * 100
        threshold = plan.alert_threshold_percent or DEFAULT_OVERSPEND_ALERT_PERCENT
        if consumed < threshold:
            continue

        overrun = consumed >= 100
        cards.append(
            _rec(
                RecommendationType.BUDGET,
                ("Budget overrun" if overrun else "Approaching budget limit"),
                (
                    f"'{plan.project.name}' has spent {spent:,.0f} of "
                    f"{total:,.0f} ETB ({consumed:.0f}%"
                    + (
                        f") — {spent - total:,.0f} ETB over budget. Freeze "
                        "discretionary spend and re-forecast."
                        if overrun
                        else f"), past its {threshold}% alert threshold. "
                        "Review upcoming commitments."
                    )
                ),
                severity="critical" if overrun else "warning",
                link=f"/projects/{plan.project_id}",
                data={
                    "project_id": plan.project_id,
                    "spent": round(spent, 2),
                    "budget": round(total, 2),
                    "consumed_percent": round(consumed, 2),
                    "threshold_percent": threshold,
                },
            )
        )
    # Worst offenders first.
    cards.sort(key=lambda c: c["data"]["consumed_percent"], reverse=True)
    return cards


# --------------------------------------------------------------------------
# Materials (SRS line 590 "Materials", §6.3 reorder thresholds)
# --------------------------------------------------------------------------


def material_reorder(user, project=None):
    """Recommend reordering materials that have dropped below threshold."""
    low = Material.objects.filter(balance__lt=F("min_threshold"))
    if project is not None:
        # Only materials this project has actually drawn on.
        low = low.filter(movements__project_id=project).distinct()

    recs = []
    for material in low:
        suggested = (material.min_threshold * REORDER_TARGET_MULTIPLIER) - material.balance
        price_hint = ""
        if material.unit_price:
            price_hint = f" (≈ {material.unit_price * suggested:,.0f} ETB)"
        recs.append(
            _rec(
                RecommendationType.MATERIAL,
                f"Reorder {material.name}",
                f"Stock is {material.balance:g} {material.unit}, below the "
                f"threshold of {material.min_threshold:g}. Suggested order: "
                f"{suggested:g} {material.unit}{price_hint}.",
                severity="warning",
                link="/materials",
                data={
                    "material_id": material.id,
                    "balance": float(material.balance),
                    "min_threshold": float(material.min_threshold),
                    "suggested_quantity": float(suggested),
                    "unit": material.unit,
                },
            )
        )
    return recs


# --------------------------------------------------------------------------
# Suppliers (SRS line 590 "Suppliers", §6.3 "supplier suggestions by
# historical price")
# --------------------------------------------------------------------------


def supplier_preference(user, project=None):
    """Recommend the cheapest proven supplier per material.

    Averages ``unit_cost`` across recorded stock-in purchases grouped by
    (material, supplier), then compares the best supplier against what the
    tenant has paid on average for that material. A supplier must clear
    ``SUPPLIER_MIN_PURCHASES`` to count as a trend rather than a one-off, and
    must beat the average by ``SUPPLIER_MIN_SAVING`` before it is worth a card.

    Emits nothing until real purchase history exists — silence is preferable to
    a procurement recommendation drawn from one data point.
    """
    purchases = MaterialMovement.objects.filter(
        movement_type=MovementType.STOCK_IN,
        unit_cost__isnull=False,
    ).exclude(supplier="")
    if project is not None:
        purchases = purchases.filter(project_id=project)

    grouped = (
        purchases.values("material_id", "material__name", "material__unit", "supplier")
        .annotate(avg_cost=Avg("unit_cost"), purchases=Count("id"))
        .order_by("material_id", "avg_cost")
    )

    by_material = {}
    for row in grouped:
        by_material.setdefault(row["material_id"], []).append(row)

    cards = []
    for rows in by_material.values():
        # Need at least two suppliers to have a preference between them.
        if len(rows) < 2:
            continue
        credible = [r for r in rows if r["purchases"] >= SUPPLIER_MIN_PURCHASES]
        if not credible:
            continue

        best = credible[0]
        overall_avg = sum(float(r["avg_cost"]) * r["purchases"] for r in rows) / sum(
            r["purchases"] for r in rows
        )
        best_avg = float(best["avg_cost"])
        if overall_avg <= 0:
            continue
        saving = (overall_avg - best_avg) / overall_avg
        if saving < SUPPLIER_MIN_SAVING:
            continue

        cards.append(
            _rec(
                RecommendationType.SUPPLIER,
                f"Preferred supplier for {best['material__name']}",
                f"{best['supplier']} averaged {best_avg:,.2f} ETB/"
                f"{best['material__unit']} across {best['purchases']} purchase(s) — "
                f"{saving:.0%} below your average of {overall_avg:,.2f}. "
                f"Prefer them on the next order.",
                link="/materials",
                data={
                    "material_id": best["material_id"],
                    "supplier": best["supplier"],
                    "supplier_avg_cost": round(best_avg, 2),
                    "overall_avg_cost": round(overall_avg, 2),
                    "saving_percent": round(saving * 100, 2),
                    "purchases": best["purchases"],
                    "alternatives": [
                        {
                            "supplier": r["supplier"],
                            "avg_cost": round(float(r["avg_cost"]), 2),
                            "purchases": r["purchases"],
                        }
                        for r in rows
                    ],
                },
            )
        )

    cards.sort(key=lambda c: c["data"]["saving_percent"], reverse=True)
    return cards[:SUPPLIER_MAX_CARDS]


# --------------------------------------------------------------------------
# Workforce (SRS line 590 "Workforce", line 1025 "Reassign Worker X to
# Project B — underutilized this week")
# --------------------------------------------------------------------------


def _understaffed_project(user):
    """The active project carrying the fewest workers — the reassignment target."""
    from apps.projects.constants import ProjectStatus
    from apps.projects.models import Project

    return (
        Project.objects.filter(
            status__in=[ProjectStatus.PLANNED, ProjectStatus.IN_PROGRESS]
        )
        .annotate(
            worker_count=Count(
                "worker_assignments", filter=Q(worker_assignments__is_active=True)
            )
        )
        .order_by("worker_count", "id")
        .first()
    )


def workforce_balance(user, project=None):
    """Surface idle and underutilized workers, naming where to move them."""
    from apps.workforce.models import AttendanceStatus, Worker

    cards = []
    target = _understaffed_project(user)
    target_hint = f" Consider assigning them to '{target.name}'." if target else ""

    idle = Worker.objects.filter(is_active=True).exclude(
        assignments__is_active=True
    ).distinct()
    if project is not None:
        idle = Worker.objects.none()

    idle_count = idle.count()
    if idle_count:
        names = ", ".join(w.full_name for w in idle[:3])
        cards.append(
            _rec(
                RecommendationType.WORKFORCE,
                "Idle workforce",
                f"{idle_count} active worker(s) are not assigned to any project "
                f"({names}{'…' if idle_count > 3 else ''}).{target_hint}",
                severity="warning",
                link="/workforce",
                data={
                    "idle_count": idle_count,
                    "target_project_id": target.id if target else None,
                    "worker_ids": list(idle.values_list("id", flat=True)[:10]),
                },
            )
        )

    # Underutilized: assigned, but attended less than half the trailing week.
    window_start = timezone.localdate() - timedelta(days=UTILIZATION_WINDOW_DAYS)
    attended = Q(attendance__date__gte=window_start) & Q(
        attendance__status__in=[AttendanceStatus.PRESENT, AttendanceStatus.LATE]
    )
    assigned = Worker.objects.filter(is_active=True, assignments__is_active=True)
    if project is not None:
        assigned = assigned.filter(assignments__project_id=project)

    underutilized = [
        worker
        for worker in assigned.annotate(
            # distinct=True: filtering on ``assignments`` joins that table, so a
            # worker on two active projects would otherwise have every
            # attendance row counted once per assignment and look fully utilized.
            days_present=Count("attendance", filter=attended, distinct=True)
        ).distinct()
        if worker.days_present / UTILIZATION_WINDOW_DAYS < UTILIZATION_FLOOR
    ]
    if underutilized:
        names = ", ".join(w.full_name for w in underutilized[:3])
        cards.append(
            _rec(
                RecommendationType.WORKFORCE,
                "Underutilized this week",
                f"{len(underutilized)} assigned worker(s) attended under "
                f"{UTILIZATION_FLOOR:.0%} of the last {UTILIZATION_WINDOW_DAYS} days "
                f"({names}{'…' if len(underutilized) > 3 else ''}).{target_hint}",
                link="/workforce",
                data={
                    "underutilized_count": len(underutilized),
                    "window_days": UTILIZATION_WINDOW_DAYS,
                    "target_project_id": target.id if target else None,
                    "worker_ids": [w.id for w in underutilized[:10]],
                },
            )
        )
    return cards


# --------------------------------------------------------------------------
# Billing (SRS §4.10 quota nudge)
# --------------------------------------------------------------------------


def quota_nudge(user):
    """Nudge an upgrade when a plan quota is ≥80% consumed."""
    if user.tenant_id is None:
        return None
    usage = get_usage(user.tenant)
    for resource in ("projects", "users", "storage_mb"):
        used = usage[resource]["used"]
        limit = usage[resource]["limit"]
        if limit and limit > 0 and (used / limit) >= QUOTA_NUDGE_RATIO:
            return _rec(
                RecommendationType.BILLING,
                "Approaching plan limit",
                f"You have used {used} of {limit} {resource.replace('_', ' ')} "
                f"on the {usage['plan_name']} plan. Consider upgrading.",
                severity="warning",
                link="/billing",
                data={
                    "resource": resource,
                    "used": used,
                    "limit": limit,
                    "plan": usage["plan_name"],
                },
            )
    return None


# --------------------------------------------------------------------------
# Aggregation
# --------------------------------------------------------------------------


def recommendations_for(user, *, rec_type=None, project=None):
    """Aggregate recommendations for the user's tenant.

    ``rec_type`` narrows to a single card type; ``project`` scopes the
    project-aware rules to one project. Optional AI insights lead when enabled
    (see ``ai.generate_ai_insights``), followed by the deterministic cards.
    AI failures degrade silently to rule-based only.
    """
    cards = []

    if rec_type in (None, RecommendationType.AI) and project is None:
        cards.extend(ai.generate_ai_insights(user))

    if rec_type in (None, RecommendationType.BUDGET):
        reference = budget_reference(user, exclude_project=project)
        if reference:
            cards.append(reference)
        cards.extend(overspend_warning(user, project=project))

    if rec_type in (None, RecommendationType.SUPPLIER):
        cards.extend(supplier_preference(user, project=project))

    if rec_type in (None, RecommendationType.WORKFORCE):
        cards.extend(workforce_balance(user, project=project))

    if rec_type in (None, RecommendationType.BILLING) and project is None:
        nudge = quota_nudge(user)
        if nudge:
            cards.append(nudge)

    if rec_type in (None, RecommendationType.MATERIAL):
        cards.extend(material_reorder(user, project=project))

    return cards[:MAX_CARDS]
