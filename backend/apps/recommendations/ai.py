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
import hashlib
import json
import logging
import time
import urllib.error
import urllib.request

from django.conf import settings
from django.core.cache import cache

from apps.common.tenant_context import bypass_tenant_scope

logger = logging.getLogger("wcpms")

# Cache a successful insight for an hour; cache an empty/failed result only
# briefly so a transient outage does not suppress insights for long.
_CACHE_TTL_SECONDS = 60 * 60
_EMPTY_TTL_SECONDS = 60
_STATUS_TTL_SECONDS = 15 * 60

# Process-local fallback for the last AI status when the cache backend is
# unavailable or restarted between the generation and the response read.
_last_status = None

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
_GEMINI_ATTEMPTS = 2
_RETRY_BACKOFF_SECONDS = 0.8
# Models that are not chat models / cannot generate JSON insights.
_GEMINI_SKIP_TOKENS = ("embedding", "aqa", "imagen", "image", "tts", "audio", "live", "veo", "robotics")
# Preferred Gemini chat models, best first. The configured GEMINI_MODEL is
# tried first; on 404/503/429 the next candidate is tried so one crowded or
# retired model does not leave the AI insights panel empty.
_GEMINI_PREFERRED_MODELS = (
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash-lite",
)
_GEMINI_MAX_CANDIDATES = 3
# Local rule-based insights are cached briefly so a provider outage does not
# hammer Gemini on every page load.
_FALLBACK_TTL_SECONDS = 5 * 60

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


class _ProviderError(Exception):
    """A provider call failed in a way worth reporting to the UI."""

    def __init__(self, status=None, detail="", reason="provider_error"):
        super().__init__(detail or reason)
        self.status = status
        self.detail = detail
        self.reason = reason


def _clean_key(value):
    """Strip stray quotes/whitespace pasted into hosting dashboards."""
    key = str(value or "").strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in "\"'":
        key = key[1:-1].strip()
    if key.lower().startswith("bearer "):
        key = key[7:].strip()
    return key


def _active_provider():
    """Return ``(provider, api_key, model)`` for the configured LLM, or ``None``.

    Gemini wins when both keys are present: it is the one that works out of the
    box, since it needs no extra package.
    """
    gemini_key = _clean_key(getattr(settings, "GEMINI_API_KEY", ""))
    if gemini_key:
        model = (getattr(settings, "GEMINI_MODEL", "") or "gemini-flash-latest").strip()
        return "gemini", gemini_key, model
    openai_key = _clean_key(getattr(settings, "OPENAI_API_KEY", ""))
    if openai_key:
        return "openai", openai_key, (getattr(settings, "OPENAI_MODEL", "gpt-4o-mini") or "gpt-4o-mini").strip()
    return None


def _status_key(tenant_id, name, model):
    return f"ai_insight_status:{tenant_id}:{name}:{model}"


def _record_status(tenant_id, name, model, *, ok, reason, message, provider=None):
    global _last_status
    status = {
        "ok": ok,
        "reason": reason,
        "message": message,
        "provider": provider or name,
        "model": model,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    _last_status = status
    if tenant_id is not None and name:
        try:
            cache.set(_status_key(tenant_id, name, model), status, timeout=_STATUS_TTL_SECONDS)
        except Exception:  # noqa: BLE001 — status reporting is best-effort
            pass
    return status


def last_ai_status(user):
    """Describe the most recent AI insight attempt for the caller's tenant."""
    provider = _active_provider()
    if provider is None:
        return {"available": False, "ok": False, "reason": "no_provider",
                "message": "No AI provider key is configured on the server. Set GEMINI_API_KEY or OPENAI_API_KEY on the backend.",
                "provider": None, "model": None}
    name, _key, model = provider
    tenant_id = getattr(user, "tenant_id", None)
    stored = None
    if tenant_id is not None:
        try:
            stored = cache.get(_status_key(tenant_id, name, model))
        except Exception:  # noqa: BLE001
            stored = None
    if stored is None and _last_status and _last_status.get("provider") == name and _last_status.get("model") == model:
        stored = _last_status
    base = {"available": True, "provider": name, "model": model}
    if stored is None:
        return {**base, "ok": False, "reason": "not_generated",
                "message": "No AI insight has been generated yet. Open the AI insights filter or refresh insights."}
    return {**base, **stored}


def generate_ai_insights(user, *, force_refresh=False):
    """Return a list of AI insight cards for ``user`` (possibly empty).

    Safe to call unconditionally from the recommendation aggregator: it returns
    ``[]`` whenever the LLM layer is disabled, unavailable or fails. The last
    attempt's outcome is recorded (``last_ai_status``) so the SPA can explain
    *why* the feed is empty instead of a blanket "not available".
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
    if not force_refresh:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    context = _context_for(user)
    if not context:
        _record_status(tenant_id, name, model, ok=False, reason="no_context",
                       message="No portfolio data is available yet to generate AI insights.")
        return []

    try:
        if name == "gemini":
            payload, finish = _call_gemini(context, api_key, model)
        else:
            payload, finish = _call_openai(context, api_key, model), None
    except _ProviderError as exc:
        message = _provider_error_message(exc, name, model)
        logger.warning("AI insight generation failed (%s/%s): %s %s", name, model, exc.reason, exc.detail[:200])
        return _fallback_or_empty(tenant_id, name, model, context, message, reason=exc.reason)
    except Exception:  # noqa: BLE001 — the LLM must never break the endpoint.
        logger.warning(
            "AI insight generation failed (%s); using rule-based only.",
            name,
            exc_info=True,
        )
        return _fallback_or_empty(
            tenant_id, name, model, context,
            "The AI provider could not be reached. Please try again.",
        )

    insights = _parse_insights(payload)
    if insights:
        _record_status(tenant_id, name, model, ok=True, reason="ok",
                       message=f"{len(insights)} AI insight(s) generated.")
        cache.set(cache_key, insights, timeout=_CACHE_TTL_SECONDS)
        return insights

    if not payload:
        reason, message = "empty_response", "The AI provider returned an empty response."
    elif finish and finish not in {"STOP", "FINISH_REASON_STOP"}:
        reason, message = "truncated", "The AI provider stopped before returning complete insights."
    else:
        reason, message = "parse_error", "The AI provider's response could not be read."
    return _fallback_or_empty(tenant_id, name, model, context, message, reason=reason)


def _fallback_or_empty(tenant_id, name, model, context, message, reason="provider_error"):
    """Use locally-derived insights when the LLM provider is unavailable.

    Gemini's free tier returns 503 under load often enough that an empty panel
    reads as "broken". The engine's own aggregates are already in ``context``,
    so a small deterministic set of ``type='ai'`` cards is produced locally
    and the status records that the provider was unavailable. The fallback is
    cached briefly and the next explicit refresh retries the provider.
    """
    cards = _local_insights(context)
    _record_status(
        tenant_id, name, model, ok=not cards, reason=reason if not cards else "fallback",
        message=(
            message if not cards
            else "The AI provider was temporarily unavailable; showing locally generated insights. Refresh to retry."
        ),
    )
    if cards:
        try:
            cache.set(
                f"ai_insight:{tenant_id}:{name}:{model}",
                cards,
                timeout=_FALLBACK_TTL_SECONDS,
            )
        except Exception:  # noqa: BLE001
            pass
    return cards


def _local_insights(context):
    """Deterministic insights from the aggregate snapshot (no LLM needed)."""
    from .constants import RecommendationType
    from .services import _rec

    cards = []
    overrun = context.get("budget_plans_overrun") or 0
    at_risk = context.get("budget_plans_at_risk") or 0
    if overrun:
        cards.append(_rec(
            RecommendationType.AI,
            "Budget overrun detected",
            f"{overrun} project budget plan(s) are over their planned amount. "
            "Freeze discretionary spending and re-forecast the remaining work.",
            severity="critical", link="/recommendations?type=budget",
        ))
    elif at_risk:
        cards.append(_rec(
            RecommendationType.AI,
            "Budget threshold approaching",
            f"{at_risk} project budget plan(s) are close to their alert threshold. "
            "Review upcoming commitments before they exceed the budget.",
            severity="warning", link="/recommendations?type=budget",
        ))

    low_stock = context.get("materials_below_threshold") or 0
    if low_stock:
        cards.append(_rec(
            RecommendationType.AI,
            "Restock low materials",
            f"{low_stock} material(s) are below their reorder threshold. "
            "Place a purchase order before site work is delayed.",
            severity="warning", link="/recommendations?type=material",
        ))

    idle = context.get("idle_workers") or 0
    under = context.get("underutilized_workers") or 0
    if idle or under:
        cards.append(_rec(
            RecommendationType.AI,
            "Workforce allocation gap",
            f"{idle} worker(s) have no active assignment and {under} are "
            "underutilized this week. Reassign them to the busiest active site.",
            severity="warning" if idle or under > 1 else "info",
            link="/recommendations?type=workforce",
        ))

    spread = context.get("max_supplier_price_spread_percent") or 0
    if spread >= 10:
        cards.append(_rec(
            RecommendationType.AI,
            "Supplier price spread",
            f"Supplier prices for a material vary by up to {spread:.0f}%. "
            "Compare suppliers and prefer the cheapest proven option.",
            severity="info", link="/recommendations?type=supplier",
        ))

    if not cards:
        total = context.get("projects_total") or 0
        cards.append(_rec(
            RecommendationType.AI,
            "Portfolio looks stable",
            f"No budget, stock or workforce pressure detected across {total} "
            "project(s). Keep recording data for sharper insights.",
            severity="info", link="/dashboard",
        ))
    return cards[:_MAX_INSIGHTS]


def _provider_error_message(exc, name, model):
    status = exc.status
    if status in (400, 401, 403) and ("api key" in exc.detail.lower() or "key" in exc.detail.lower() or status == 401):
        return f"The {name} API key was rejected. Check {name.upper()}_API_KEY on the backend (valid key, no quotes or spaces)."
    if status == 404 or exc.reason == "model_not_found":
        return f"The configured {name} model '{model}' is not available for this API key. Set {name.upper()}_MODEL to an available model."
    if status == 429:
        return f"The {name} API rate limit was reached. Try again in a moment or upgrade the provider plan."
    if status in _RETRYABLE_STATUS or exc.reason == "timeout":
        return f"The {name} service is temporarily unavailable. Please try again shortly."
    return "The AI provider could not be reached. Please try again."


def _gemini_model_candidates(api_key, primary):
    """Return candidate Gemini models: configured first, then available flash models.

    The configured model is always tried first. When it is unavailable
    (retired alias, not enabled for this key, or overloaded), the next
    available ``generateContent`` model is tried so the AI insights panel does
    not go empty because of one model's outage.
    """
    candidates = [primary]
    for model in _GEMINI_PREFERRED_MODELS:
        if model not in candidates:
            candidates.append(model)
    cache_key = "ai_gemini_available:" + hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
    available = None
    try:
        available = cache.get(cache_key)
    except Exception:  # noqa: BLE001
        available = None
    if available is None:
        available = []
        try:
            request = urllib.request.Request(
                _GEMINI_ENDPOINT,
                headers={"x-goog-api-key": api_key},
                method="GET",
            )
            with urllib.request.urlopen(request, timeout=getattr(settings, "GEMINI_TIMEOUT_SECONDS", 20)) as response:
                listing = json.load(response)
            for item in listing.get("models") or []:
                name = str(item.get("name", ""))
                short = name.split("/", 1)[-1]
                methods = item.get("supportedGenerationMethods") or []
                lowered = short.lower()
                if "generateContent" not in methods:
                    continue
                if any(token in lowered for token in _GEMINI_SKIP_TOKENS):
                    continue
                available.append(short)
        except Exception:  # noqa: BLE001 — fallback lookup is best-effort
            available = []
        try:
            cache.set(cache_key, available, timeout=60 * 30)
        except Exception:  # noqa: BLE001
            pass
    # Prefer listed available models first, then the static preferred list.
    for model in available:
        if model not in candidates:
            candidates.append(model)
    return candidates


def _gemini_post(body, api_key, model, max_tokens):
    request = urllib.request.Request(
        f"{_GEMINI_ENDPOINT}/{model}:generateContent",
        data=json.dumps({**body, "generationConfig": {**body["generationConfig"], "maxOutputTokens": max_tokens}}).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    timeout = getattr(settings, "GEMINI_TIMEOUT_SECONDS", 20)
    for attempt in range(1, _GEMINI_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:500]
            except Exception:  # noqa: BLE001
                pass
            if exc.code in _RETRYABLE_STATUS and attempt < _GEMINI_ATTEMPTS:
                logger.info(
                    "Gemini returned %s for %s; retrying (attempt %s/%s).",
                    exc.code, model, attempt + 1, _GEMINI_ATTEMPTS,
                )
                time.sleep(_RETRY_BACKOFF_SECONDS * attempt)
                continue
            reason = (
                "model_not_found"
                if exc.code == 404 or (exc.code == 400 and "model" in detail.lower())
                else ("rate_limit" if exc.code == 429 else "provider_error")
            )
            raise _ProviderError(exc.code, detail, reason=reason) from exc
        except TimeoutError as exc:
            raise _ProviderError(None, str(exc), reason="timeout") from exc
        except urllib.error.URLError as exc:
            if isinstance(getattr(exc, "reason", None), TimeoutError):
                raise _ProviderError(None, str(exc), reason="timeout") from exc
            raise _ProviderError(None, str(exc), reason="provider_error") from exc


def _call_gemini(context, api_key, model):
    """POST the aggregate snapshot to Gemini and return ``(raw JSON text, finishReason)``.

    Uses ``urllib`` rather than a Google SDK so the LLM layer adds no
    dependency, and passes the key in the ``x-goog-api-key`` header rather than
    the query string so it cannot leak into request logs.
    """
    body = {
        "system_instruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": _user_prompt(context)}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.3,
        },
    }
    used_model = model
    data = None
    last_error = None
    candidates = _gemini_model_candidates(api_key, model)[:_GEMINI_MAX_CANDIDATES]
    for candidate in candidates:
        try:
            data = _gemini_post(body, api_key, candidate, _GEMINI_MAX_OUTPUT_TOKENS)
            used_model = candidate
            last_error = None
            break
        except _ProviderError as exc:
            last_error = exc
            if exc.reason in {"model_not_found", "provider_error", "rate_limit"} or exc.status in _RETRYABLE_STATUS:
                logger.warning(
                    "Gemini model '%s' failed (%s %s); trying next candidate.",
                    candidate, exc.status, exc.reason,
                )
                continue
            raise
    if data is None:
        raise last_error or _ProviderError(reason="model_not_found")

    candidates = data.get("candidates") or []
    if not candidates:
        # A safety block or an empty completion — nothing to narrate.
        logger.warning("Gemini returned no candidates for AI insights.")
        return "", None
    candidate = candidates[0]
    finish = candidate.get("finishReason")
    parts = (candidate.get("content") or {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts)

    if finish == "MAX_TOKENS":
        # Reasoning crowded out the JSON — retry once with double the budget.
        logger.info("Gemini hit MAX_TOKENS for AI insights; retrying with a larger output budget.")
        data = _gemini_post(body, api_key, used_model, _GEMINI_MAX_OUTPUT_TOKENS * 2)
        candidates = data.get("candidates") or []
        if candidates:
            candidate = candidates[0]
            finish = candidate.get("finishReason")
            parts = (candidate.get("content") or {}).get("parts") or []
            text = "".join(part.get("text", "") for part in parts)

    if finish and finish not in {"STOP", "FINISH_REASON_STOP"}:
        # MAX_TOKENS here means reasoning crowded out the JSON, which would
        # otherwise surface only as an unexplained parse failure downstream.
        logger.warning(
            "Gemini stopped early for AI insights (finishReason=%s, model=%s); "
            "raise _GEMINI_MAX_OUTPUT_TOKENS if this recurs.",
            finish, used_model,
        )
    return text, finish


def _call_openai(context, api_key, model):
    """Call OpenAI's chat completions and return the raw JSON text."""
    try:
        import openai
    except ImportError:
        logger.warning("openai package not installed; skipping AI insights.")
        raise _ProviderError(None, "openai package not installed", reason="provider_error")

    client = openai.OpenAI(api_key=api_key, timeout=settings.OPENAI_TIMEOUT_SECONDS)
    try:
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
    except Exception as exc:  # noqa: BLE001 — normalise provider errors
        status = getattr(exc, "status_code", None)
        detail = str(exc)
        reason = "model_not_found" if status == 404 else "provider_error"
        raise _ProviderError(status, detail, reason=reason) from exc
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
