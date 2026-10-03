"""
Tunables and card types for the recommendation engine (SRS §3.2, §4.10, §6.3).

Every threshold the rules branch on lives here rather than inline, so the
engine's behaviour can be retuned without touching the rule bodies.
"""

# --- Card taxonomy -------------------------------------------------------
# ``type`` on each card emitted by ``services._rec``. The SPA keys its icon
# and accent off these values (frontend/src/pages/Dashboard.jsx), so keep the
# two in sync.


class RecommendationType:
    BUDGET = "budget"
    MATERIAL = "material"
    SUPPLIER = "supplier"
    WORKFORCE = "workforce"
    BILLING = "billing"
    AI = "ai"


ALL_TYPES = (
    RecommendationType.BUDGET,
    RecommendationType.MATERIAL,
    RecommendationType.SUPPLIER,
    RecommendationType.WORKFORCE,
    RecommendationType.BILLING,
    RecommendationType.AI,
)

SEVERITIES = ("info", "warning", "critical")

# --- Phase 2 (SRS §6.3) --------------------------------------------------
# "Phase 2 introduces collaborative-filtering and similarity-based
# recommendations once at least 50 completed projects have accumulated in the
# database." Below this count the engine stays on the Phase 1 cold-start
# heuristics, so it degrades gracefully instead of extrapolating from noise.
PHASE2_MIN_COMPLETED_PROJECTS = 50

# Nearest-neighbour breadth for the similarity engine.
SIMILARITY_TOP_K = 5

# Feature weights for ``similarity.similarity_score``. Budget dominates —
# it is what the reference-budget card is predicting — with duration and
# location as secondary signals and scope (task/milestone count) last.
SIMILARITY_WEIGHTS = {
    "budget": 0.45,
    "duration": 0.25,
    "location": 0.20,
    "scope": 0.10,
}

# A neighbour must clear this similarity score (0..1) to inform the estimate.
SIMILARITY_MIN_SCORE = 0.35

# --- Budget ---------------------------------------------------------------
# A proposed budget is flagged when it sits this far outside the comparable
# set's average (fraction, so 0.25 == ±25%).
BUDGET_VARIANCE_BAND = 0.25

# --- Overspend (SRS §6.3 "warning-on-overspend") -------------------------
# BudgetPlan carries its own ``alert_threshold_percent`` (default 90); this is
# the fallback when a plan has none set.
DEFAULT_OVERSPEND_ALERT_PERCENT = 90

# --- Materials -----------------------------------------------------------
# Suggested reorder quantity = (min_threshold * this) - balance, i.e. restock
# to twice the threshold so the buffer survives the next draw-down.
REORDER_TARGET_MULTIPLIER = 2

# --- Suppliers -----------------------------------------------------------
# A supplier must have at least this many recorded purchases before its
# average price is treated as a trend rather than a one-off.
SUPPLIER_MIN_PURCHASES = 2

# Only recommend switching when the cheapest supplier beats the material's
# average paid price by at least this fraction.
SUPPLIER_MIN_SAVING = 0.03

# Cap supplier cards so one messy catalog cannot flood the panel.
SUPPLIER_MAX_CARDS = 3

# --- Workforce -----------------------------------------------------------
# Trailing window for the utilization calculation, in days.
UTILIZATION_WINDOW_DAYS = 7

# Attendance rate (present+late / window) below which a worker counts as
# underutilized — the SRS example is "underutilized this week".
UTILIZATION_FLOOR = 0.5

# --- Billing -------------------------------------------------------------
# Quota consumption fraction that triggers the upgrade nudge (SRS §4.10:
# "Tenant on Standard plan: 80% of project quota used — consider upgrading").
QUOTA_NUDGE_RATIO = 0.8

# --- Output --------------------------------------------------------------
# Hard cap on cards returned by the aggregate feed.
MAX_CARDS = 12
