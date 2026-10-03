"""
LLM-backed "AI Insights" — an *additive* commentary layer over the
recommendation engine (SRS §4.10 "AI-driven recommendations").

This is **not** SRS §6.3 Phase 2. Phase 2 is the similarity / nearest-neighbour
engine in ``similarity.py``, which is deterministic and runs with no external
service. This module is a separate, optional enrichment that narrates the
tenant's aggregates; the product is fully functional without it.

This module is the *only* place an LLM provider is touched, so the provider
stays swappable and the rest of the app carries no hard dependency on one. Two
providers are supported and picked by whichever key is configured:

* **Gemini** (``GEMINI_API_KEY``) — called over plain HTTPS through the stdlib,
  so it needs no extra package. Preferred when both keys are set.
* **OpenAI** (``OPENAI_API_KEY``) — requires ``pip install openai``.

The LLM is strictly optional and never on the critical path:

* if no key is configured, the provider's package is missing, or the API call
  errors / times out, ``generate_ai_insights`` returns ``[]`` and the endpoint
  falls back to its rule-based cards;
* only **aggregate** figures are sent to the provider — never names, emails or
  any other tenant PII (data minimisation, SRS §4.11).

Results are cached per tenant *and per provider/model*, so switching either one
does not keep serving the previous provider's commentary.
"""
import json
import logging
import time

from django.conf import settings
from django.core.cache import cache

from apps.common.tenant_context import bypass_tenant_scope

logger = logging.getLogger("wcpms")

# Cache a successful insight for an hour; cache an empty/failed result only
# briefly so a transient outage does not suppress insights for long.
_CACHE_TTL_SECONDS = 60 * 60
_EMPTY_TTL_SECONDS = 60

# Hard caps to keep responses cheap, fast and well-formed.
_MAX_INSIGHTS = 3
_MAX_TOKENS = 500
_ALLOWED_SEVERITY = {"info", "warning", "critical"}

# Gemini's newer flash models spend part of their output budget on internal
# reasoning before emitting the JSON, so a tight cap truncates the answer
# mid-object and it fails to parse. Measured on the real payload: ~900 reasoning
# tokens against only ~165 for the JSON itself, so the budget is set well clear
# of that rather than trying to switch reasoning off — a `thinkingConfig` a model
# doesn't accept is a 400, which would disable insights altogether, and
# `GEMINI_MODEL` defaults to a moving alias whose target can change.
_GEMINI_MAX_OUTPUT_TOKENS = 3000
_GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"

# Gemini's free tier returns 503 "Service Unavailable" often under load
# (observed on every flash model, so it is not model-specific) and it can hit
# several calls in a row. Those fail immediately, so a couple of cheap retries
# convert most of them into a hit instead of letting the insight cards flicker
# in and out between requests. Deliberately *not* retried on timeout: that would
# multiply an already-slow request, and this layer is never on the critical path.
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
_GEMINI_ATTEMPTS = 3
_RETRY_BACKOFF_SECONDS = 0.8

_SYSTEM_PROMPT = (
    "You are a portfolio advisor for a construction project management system. "
    "Given aggregate metrics about a company's projects, budget, materials and "
    "workforce, produce at most 3 short, specific, actionable insights. "
    "Respond ONLY with a JSON object of the form "
    '{"insights": [{"title": "...", "message": "...", '
    '"severity": "info|warning|critical"}]}. '
    "Keep each title under 8 words and each message under 240 characters. "
    "Base every statement strictly on the numbers provided; never invent data."
)


def _active_provider():
    """Return ``(provider, api_key, model)`` for the configured LLM, or ``None``.

    Gemini wins when both keys are present: it is the one that works out of the
    box, since it needs no extra package.
    """
    gemini_key = getattr(settings, "GEMINI_API_KEY", "")
    if gemini_key:
        model = getattr(settings, "GEMINI_MODEL", "") or "gemini-flash-latest"
        return "gemini", gemini_key, model
    openai_key = getattr(settings, "OPENAI_API_KEY", "")
    if openai_key:
        return "openai", openai_key, getattr(settings, "OPENAI_MODEL", "gpt-4o-mini")
    return None


def generate_ai_insights(user):
    """Return a list of AI insight cards for ``user`` (possibly empty).

    Safe to call unconditionally from the recommendation aggregator: it returns
    ``[]`` whenever the LLM layer is disabled, unavailable or fails.
    """
    provider = _active_provider()
    if provider is None:
        return []
    name, api_key, model = provider

    tenant_id = getattr(user, "tenant_id", None)
    if not tenant_id:
        # Super Admin / system users have no single-tenant portfolio.
        return []

    # Provider + model in the key so switching either one is picked up at once
    # instead of being masked by the previous provider's cached commentary.
    cache_key = f"ai_insight:{tenant_id}:{name}:{model}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    context = _context_for(user)
    if not context:
        return []

    try:
        if name == "gemini":
            payload = _call_gemini(context, api_key, model)
        else:
            payload = _call_openai(context, api_key, model)
    except Exception:  # noqa: BLE001 — the LLM must never break the endpoint.
        logger.warning(
            "AI insight generation failed (%s); using rule-based only.",
            name,
            exc_info=True,
        )
        payload = ""

    insights = _parse_insights(payload)
    cache.set(
        cache_key,
        insights,
        timeout=_CACHE_TTL_SECONDS if insights else _EMPTY_TTL_SECONDS,
    )
    return insights


def _call_gemini(context, api_key, model):
    """POST the aggregate snapshot to Gemini and return the raw JSON text.

    Uses ``urllib`` rather than a Google SDK so the LLM layer adds no
    dependency, and passes the key in the ``x-goog-api-key`` header rather than
    the query string so it cannot leak into request logs.
    """
    import urllib.error
    import urllib.request

    body = {
        "system_instruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": _user_prompt(context)}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "maxOutputTokens": _GEMINI_MAX_OUTPUT_TOKENS,
            "temperature": 0.3,
        },
    }
    request = urllib.request.Request(
        f"{_GEMINI_ENDPOINT}/{model}:generateContent",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    timeout = getattr(settings, "GEMINI_TIMEOUT_SECONDS", 20)

    for attempt in range(1, _GEMINI_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            if exc.code in _RETRYABLE_STATUS and attempt < _GEMINI_ATTEMPTS:
                logger.info(
                    "Gemini returned %s; retrying once for AI insights.", exc.code
                )
                time.sleep(_RETRY_BACKOFF_SECONDS)
                continue
            raise

    candidates = data.get("candidates") or []
    if not candidates:
        # A safety block or an empty completion — nothing to narrate.
        logger.warning("Gemini returned no candidates for AI insights.")
        return ""
    candidate = candidates[0]
    finish = candidate.get("finishReason")
    if finish and finish not in {"STOP", "FINISH_REASON_STOP"}:
        # MAX_TOKENS here means reasoning crowded out the JSON, which would
        # otherwise surface only as an unexplained parse failure downstream.
        logger.warning(
            "Gemini stopped early for AI insights (finishReason=%s); "
            "raise _GEMINI_MAX_OUTPUT_TOKENS if this recurs.",
            finish,
        )
    parts = (candidate.get("content") or {}).get("parts") or []
    return "".join(part.get("text", "") for part in parts)


def _call_openai(context, api_key, model):
    """Call OpenAI's chat completions and return the raw JSON text."""
    try:
        import openai
    except ImportError:
        logger.warning("openai package not installed; skipping AI insights.")
        return ""

    client = openai.OpenAI(api_key=api_key, timeout=settings.OPENAI_TIMEOUT_SECONDS)
    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        max_tokens=_MAX_TOKENS,
        temperature=0.3,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": _user_prompt(context)},
        ],
    )
    return response.choices[0].message.content or ""


def _context_for(user):
    """Aggregate, PII-free snapshot of the user's tenant portfolio.

    Deliberately counts and ratios only — no project names, worker names or
    supplier names — so the promise in this module's docstring holds even as new
    signals are added.
    """
    from datetime import timedelta

    from django.db.models import Avg, Count, F, Q, Sum
    from django.utils import timezone

    from apps.budget.models import BudgetPlan, Expense
    from apps.materials.models import Material, MaterialMovement, MovementType
    from apps.projects.services import visible_projects_for
    from apps.tenants.services import get_usage
    from apps.workforce.models import AttendanceStatus, Worker

    from . import similarity
    from .constants import UTILIZATION_FLOOR, UTILIZATION_WINDOW_DAYS

    tenant_id = getattr(user, "tenant_id", None)
    if not tenant_id:
        return {}

    with bypass_tenant_scope():
        projects = visible_projects_for(user)
        status_counts = {
            row["status"]: row["c"]
            for row in projects.values("status").annotate(c=Count("id"))
        }
        budget_total = projects.aggregate(s=Sum("budget_total"))["s"] or 0
        spent = (
            Expense.all_objects.filter(tenant_id=tenant_id).aggregate(s=Sum("amount"))["s"]
            or 0
        )
        low_stock = Material.all_objects.filter(
            tenant_id=tenant_id, balance__lt=F("min_threshold")
        ).count()
        idle_workers = (
            Worker.all_objects.filter(tenant_id=tenant_id, is_active=True)
            .exclude(assignments__is_active=True)
            .distinct()
            .count()
        )

        # Budget plans at or past their own alert threshold (SRS §6.3).
        plans_at_risk = 0
        plans_overrun = 0
        for plan in BudgetPlan.all_objects.filter(tenant_id=tenant_id):
            if not plan.total_amount:
                continue
            consumed = float(plan.total_spent or 0) / float(plan.total_amount) * 100
            if consumed >= 100:
                plans_overrun += 1
            elif consumed >= (plan.alert_threshold_percent or 90):
                plans_at_risk += 1

        # Supplier price dispersion per material — how much room the tenant has
        # to negotiate, without naming any supplier.
        spreads = []
        grouped = (
            MaterialMovement.all_objects.filter(
                tenant_id=tenant_id,
                movement_type=MovementType.STOCK_IN,
                unit_cost__isnull=False,
            )
            .exclude(supplier="")
            .values("material_id", "supplier")
            .annotate(avg_cost=Avg("unit_cost"))
        )
        by_material = {}
        for row in grouped:
            by_material.setdefault(row["material_id"], []).append(float(row["avg_cost"]))
        for costs in by_material.values():
            if len(costs) >= 2 and max(costs) > 0:
                spreads.append((max(costs) - min(costs)) / max(costs))

        window_start = timezone.localdate() - timedelta(days=UTILIZATION_WINDOW_DAYS)
        attended = Q(attendance__date__gte=window_start) & Q(
            attendance__status__in=[AttendanceStatus.PRESENT, AttendanceStatus.LATE]
        )
        underutilized = sum(
            1
            for worker in Worker.all_objects.filter(
                tenant_id=tenant_id, is_active=True, assignments__is_active=True
            )
            .annotate(days_present=Count("attendance", filter=attended, distinct=True))
            .distinct()
            if worker.days_present / UTILIZATION_WINDOW_DAYS < UTILIZATION_FLOOR
        )

        usage = get_usage(user.tenant)
        completed_projects = similarity.historical_projects(user).count()
        phase = 2 if similarity.phase2_active(user) else 1

    return {
        "plan": usage["plan_name"],
        "currency": getattr(settings, "DEFAULT_CURRENCY", "ETB"),
        "engine_phase": phase,
        "projects_total": projects.count(),
        "projects_completed": completed_projects,
        "projects_by_status": status_counts,
        "budget_total": float(budget_total),
        "budget_spent": float(spent),
        "budget_plans_at_risk": plans_at_risk,
        "budget_plans_overrun": plans_overrun,
        "materials_below_threshold": low_stock,
        "materials_with_supplier_choice": len(spreads),
        "max_supplier_price_spread_percent": (
            round(max(spreads) * 100, 1) if spreads else 0
        ),
        "idle_workers": idle_workers,
        "underutilized_workers": underutilized,
        "utilization_window_days": UTILIZATION_WINDOW_DAYS,
        "usage": {k: usage[k] for k in ("projects", "users", "storage_mb")},
    }


def _user_prompt(context):
    return (
        "Here is an aggregate snapshot of a construction company's project "
        "portfolio as JSON. Analyse it and return concise, actionable insights.\n\n"
        f"{json.dumps(context, default=str)}"
    )


def _parse_insights(payload):
    """Validate the model's JSON into rule-engine-shaped cards (``type='ai'``)."""
    from .constants import RecommendationType
    from .services import _rec

    try:
        data = json.loads(payload)
    except (json.JSONDecodeError, TypeError):
        if payload:
            # Almost always a truncated response. Log it rather than silently
            # dropping the cards, so the cause is visible in the log.
            logger.warning(
                "Could not parse LLM insight JSON (%d chars); using rule-based only.",
                len(payload),
            )
        return []
    raw = data.get("insights") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        return []

    cards = []
    for item in raw[:_MAX_INSIGHTS]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        message = str(item.get("message", "")).strip()
        if not title or not message:
            continue
        severity = str(item.get("severity", "info")).strip().lower()
        if severity not in _ALLOWED_SEVERITY:
            severity = "info"
        cards.append(
            _rec(RecommendationType.AI, title, message, severity=severity, link="/dashboard")
        )
    return cards
