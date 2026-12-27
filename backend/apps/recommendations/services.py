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

from django.db.models import Avg, Count, F, Q, Sum
from django.db.models.functions import Trim
from django.utils import timezone

from apps.materials.models import Material, MaterialMovement, MovementType
from apps.projects.services import get_visible_project_or_raise, visible_projects_for
from apps.projects.constants import ProjectStatus
from apps.tenants.services import get_usage

from . import ai, similarity
from .phase1 import RecommendationService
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


def _owned(model, user):
    """Scope operational data to the caller even outside an HTTP request."""
    tenant_id = getattr(user, "tenant_id", None)
    return model.all_objects.filter(tenant_id=tenant_id) if tenant_id else model.all_objects.none()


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
        history = similarity.historical_projects(user).filter(budget_total__gt=0)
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

    plans = _owned(BudgetPlan, user).filter(
        project__in=visible_projects_for(user).filter(status__in=RecommendationService.ACTIVE_PROJECT_STATUSES),
    ).select_related("project").annotate(
        recommendation_spent=Sum("project__expenses__amount", filter=Q(project__expenses__tenant_id=user.tenant_id)),
    )
    if project is not None:
        plans = plans.filter(project_id=project)

    cards = []
    for plan in plans:
        if not plan.total_amount:
            continue
        spent = float(plan.recommendation_spent or 0)
        total = float(plan.total_amount)
        if total <= 0:
            continue
        consumed = spent / total * 100
        threshold = plan.alert_threshold_percent or DEFAULT_OVERSPEND_ALERT_PERCENT
        if consumed < threshold:
            continue

        overrun = consumed > 100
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
                    "project_name": plan.project.name,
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
    low = _owned(Material, user).filter(balance__lt=F("min_threshold"))
    if project is not None:
        # Only materials this project has actually drawn on.
        low = low.filter(movements__project_id=project, movements__tenant_id=user.tenant_id).distinct()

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
                severity="critical" if material.balance <= 0 else "warning",
                link="/materials",
                data={
                    "material_id": material.id,
                    "project_id": project,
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
    """Recommend the cheapest supplier per material from purchase history.

    Averages ``unit_cost`` across recorded stock-in purchases grouped by
    (material, supplier), then compares the best supplier against what the
    tenant has paid on average for that material. A supplier with
    ``SUPPLIER_MIN_PURCHASES`` or more purchases is treated as proven; when no
    supplier has repeat history yet, the cheapest recorded supplier is still
    suggested so a small purchase log yields guidance instead of silence. The
    best supplier must beat the average by ``SUPPLIER_MIN_SAVING`` before it is
    worth a card.
    """
    purchases = _owned(MaterialMovement, user).filter(
        movement_type=MovementType.STOCK_IN,
        unit_cost__gt=0,
        quantity__gt=0,
        material__tenant_id=user.tenant_id,
    ).exclude(supplier="")
    # Ignore whitespace-only names and normalise surrounding spaces.
    purchases = purchases.annotate(supplier_name=Trim("supplier")).exclude(supplier_name="")
    if project is not None:
        # Stock-in normally has no project; use purchase history for materials
        # issued to this project, including purchases into the central store.
        material_ids = _owned(MaterialMovement, user).filter(project_id=project).values("material_id")
        purchases = purchases.filter(material_id__in=material_ids)

    grouped = (
        purchases.values("material_id", "material__name", "material__unit", "supplier_name")
        .annotate(avg_cost=Avg("unit_cost"), purchases=Count("id"))
        .order_by("material_id", "avg_cost")
    )

    by_material = {}
    for row in grouped:
        bucket = by_material.setdefault(row["material_id"], {})
        # Merge the same supplier typed with different casing/spacing.
        key = row["supplier_name"].strip().lower()
        count = row["purchases"]
        total = float(row["avg_cost"]) * count
        entry = bucket.get(key)
        if entry is None:
            bucket[key] = {
                "material_id": row["material_id"],
                "material__name": row["material__name"],
                "material__unit": row["material__unit"],
                "supplier": row["supplier_name"],
                "avg_cost": total / count,
                "purchases": count,
            }
        else:
            merged = entry["purchases"] + count
            entry["avg_cost"] = (entry["avg_cost"] * entry["purchases"] + total) / merged
            entry["purchases"] = merged

    cards = []
    carded_materials = set()
    for bucket in by_material.values():
        rows = sorted(bucket.values(), key=lambda r: r["avg_cost"])
        # Need at least two suppliers to have a preference between them.
        if len(rows) < 2:
            continue
        credible = [r for r in rows if r["purchases"] >= SUPPLIER_MIN_PURCHASES]
        if not credible:
            # No repeat-purchase supplier yet: still compare the recorded
            # suppliers so the cheapest one is surfaced.
            credible = rows

        best = credible[0]
        overall_avg = sum(r["avg_cost"] * r["purchases"] for r in rows) / sum(
            r["purchases"] for r in rows
        )
        best_avg = best["avg_cost"]
        if overall_avg <= 0:
            continue
        saving = (overall_avg - best_avg) / overall_avg
        if saving < SUPPLIER_MIN_SAVING:
            continue

        proven = best["purchases"] >= SUPPLIER_MIN_PURCHASES
        history = (
            f"across {best['purchases']} purchase(s)"
            if proven
            else f"on {best['purchases']} recorded purchase (repeat purchases sharpen this)"
        )
        cards.append(
            _rec(
                RecommendationType.SUPPLIER,
                f"Preferred supplier for {best['material__name']}",
                f"{best['supplier']} averaged {best_avg:,.2f} ETB/"
                f"{best['material__unit']} {history} — "
                f"{saving:.0%} below your average of {overall_avg:,.2f}. "
                f"Prefer them on the next order.",
                link="/materials",
                data={
                    "material_id": best["material_id"],
                    "project_id": project,
                    "supplier": best["supplier"],
                    "supplier_avg_cost": round(best_avg, 2),
                    "overall_avg_cost": round(overall_avg, 2),
                    "saving_percent": round(saving * 100, 2),
                    "purchases": best["purchases"],
                    "proven": proven,
                    "alternatives": [
                        {
                            "supplier": r["supplier"],
                            "avg_cost": round(r["avg_cost"], 2),
                            "purchases": r["purchases"],
                        }
                        for r in rows
                    ],
                },
            )
        )
        carded_materials.add(best["material_id"])

    cards.sort(key=lambda c: c["data"]["saving_percent"], reverse=True)

    # Suppliers recorded without a price cannot be compared. Say so instead of
    # staying silent when a material already has several suppliers on file.
    all_purchases = _owned(MaterialMovement, user).filter(
        movement_type=MovementType.STOCK_IN,
        material__tenant_id=user.tenant_id,
    )
    if project is not None:
        material_ids = _owned(MaterialMovement, user).filter(project_id=project).values("material_id")
        all_purchases = all_purchases.filter(material_id__in=material_ids)

    supplier_sets = {}
    for row in all_purchases.values(
        "material_id", "material__name", "material__unit", "supplier", "unit_cost", "quantity"
    ):
        name = (row["supplier"] or "").strip()
        if not name:
            continue
        info = supplier_sets.setdefault(
            row["material_id"],
            {"name": row["material__name"], "unit": row["material__unit"], "all": set(), "priced": set()},
        )
        key = name.lower()
        info["all"].add(key)
        if row["unit_cost"] is not None and row["unit_cost"] > 0 and row["quantity"] > 0:
            info["priced"].add(key)

    for material_id, info in supplier_sets.items():
        if material_id in carded_materials or len(info["all"]) < 2 or len(info["priced"]) >= 2:
            continue
        cards.append(
            _rec(
                RecommendationType.SUPPLIER,
                f"Supplier prices needed for {info['name']}",
                f"{len(info['all'])} suppliers are recorded for "
                f"{info['name']}, but their stock-in movements have no "
                "unit cost. Record the unit cost on each stock-in to compare "
                "prices and get a preferred-supplier suggestion.",
                link="/materials",
                data={
                    "material_id": material_id,
                    "project_id": project,
                    "supplier_count": len(info["all"]),
                },
            )
        )

    return cards[:SUPPLIER_MAX_CARDS]


# --------------------------------------------------------------------------
# Workforce (SRS line 590 "Workforce", line 1025 "Reassign Worker X to
# Project B — underutilized this week")
# --------------------------------------------------------------------------


def _understaffed_project(user, project=None):
    """The active project carrying the fewest workers — the reassignment target."""
    from apps.projects.constants import ProjectStatus
    projects = visible_projects_for(user)
    if project is not None:
        projects = projects.filter(pk=project)
    return (
        projects.filter(
            status__in=[ProjectStatus.PLANNED, ProjectStatus.IN_PROGRESS]
        )
        .annotate(
            worker_count=Count(
                "worker_assignments", filter=Q(worker_assignments__is_active=True, worker_assignments__tenant_id=user.tenant_id)
            )
        )
        .order_by("worker_count", "id")
        .first()
    )


def workforce_balance(user, project=None):
    """Surface idle and underutilized workers, naming where to move them."""
    from apps.workforce.models import AttendanceStatus, ProjectAssignment, Worker

    cards = []
    target = _understaffed_project(user, project)
    target_hint = f" Consider assigning them to '{target.name}'." if target else ""

    today = timezone.localdate()
    assignments = _owned(ProjectAssignment, user).filter(
        is_active=True, assigned_date__lte=today,
        project__in=visible_projects_for(user).filter(status__in=RecommendationService.ACTIVE_PROJECT_STATUSES),
    )
    idle = _owned(Worker, user).filter(is_active=True).exclude(pk__in=assignments.values("worker_id"))
    if project is not None:
        idle = idle.none()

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
    window_start = today - timedelta(days=UTILIZATION_WINDOW_DAYS - 1)
    attended = Q(attendance__date__range=(window_start, today), attendance__tenant_id=user.tenant_id) & Q(
        attendance__status__in=[AttendanceStatus.PRESENT, AttendanceStatus.LATE]
    )
    # Only evaluate workers assigned for the whole window. A newly assigned
    # worker with no attendance history is not evidence of underutilization.
    assignments = assignments.filter(assigned_date__lte=window_start)
    if project is not None:
        assignments = assignments.filter(project_id=project)
        attended &= Q(attendance__project_id=project)
    assigned = _owned(Worker, user).filter(is_active=True, pk__in=assignments.values("worker_id"))

    underutilized = [
        worker
        for worker in assigned.annotate(
            # distinct=True: filtering on ``assignments`` joins that table, so a
            # worker on two active projects would otherwise have every
            # attendance row counted once per assignment and look fully utilized.
            days_present=Count("attendance__date", filter=attended, distinct=True),
            recorded_days=Count("attendance__date", filter=Q(attendance__date__range=(window_start, today), attendance__tenant_id=user.tenant_id) & (Q(attendance__project_id=project) if project is not None else Q()), distinct=True),
        ).distinct()
        if worker.recorded_days >= UTILIZATION_WINDOW_DAYS
        and worker.days_present / UTILIZATION_WINDOW_DAYS < UTILIZATION_FLOOR
    ]
    if underutilized:
        names = ", ".join(w.full_name for w in underutilized[:3])
        cards.append(
            _rec(
                RecommendationType.WORKFORCE,
                "Underutilized this week",
                f"{len(underutilized)} assigned worker(s) attended under "
                f"{UTILIZATION_FLOOR:.0%} of the last {UTILIZATION_WINDOW_DAYS} days "
                f"({names}{'…' if len(underutilized) > 3 else ''}). Review attendance and assignments before reallocating work.",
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


def recommendations_for(user, *, rec_type=None, project=None, include_ai=True, limit=MAX_CARDS,
                        force_ai_refresh=False):
    """Aggregate recommendations for the user's tenant.

    ``rec_type`` narrows to a single card type; ``project`` scopes the
    project-aware rules to one project. Optional AI insights lead when enabled
    (see ``ai.generate_ai_insights``), followed by the deterministic cards.
    AI failures degrade silently to rule-based only.
    """
    if not getattr(user, "tenant_id", None):
        return []
    selected_project = get_visible_project_or_raise(user, project) if project is not None else None
    cards = []

    if include_ai and rec_type in (None, RecommendationType.AI) and project is None:
        cards.extend(ai.generate_ai_insights(user, force_refresh=force_ai_refresh))

    if rec_type in (None, RecommendationType.BUDGET):
        reference = budget_reference(user, exclude_project=project, **({
            "budget": selected_project.budget_total, "location": selected_project.location,
            "start_date": selected_project.start_date, "end_date": selected_project.end_date,
        } if selected_project else {}))
        if reference:
            if selected_project:
                reference["link"] = f"/projects/{project}"
                reference["data"].update(project_id=project, project_name=selected_project.name)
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

    # Category overspend and rest-day alerts must also reach the dashboard.
    extra_types = {RecommendationType.BUDGET, RecommendationType.WORKFORCE}
    if rec_type is not None:
        extra_types &= {rec_type}
    if extra_types:
        cards.extend(RecommendationService(user, project_id=project).generate(types=extra_types))

    priority = {"critical": 0, "warning": 1, "info": 2}
    cards.sort(key=lambda card: (priority.get(card["severity"], 2), card["type"], card["title"], str(card.get("data", {}))))
    for card in cards:
        data = card.get("data", {})
        card["id"] = ":".join(str(value) for value in (
            card["type"], card["title"], data.get("project_id", ""),
            data.get("category_id", ""), data.get("material_id", ""), data.get("worker_id", ""),
        ))
    return cards if limit is None else cards[:limit]
