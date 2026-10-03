# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

WCPMS — a multi-tenant SaaS for construction project management, spanning three party types
(**Client/owner**, **Contractor**, **Consultant**). Django 5 + DRF backend (`backend/`), React 18 +
Vite SPA (`frontend/`). See `README.md` for the feature tour and the demo-login table.

The implementation tracks a formal SRS. Docstrings cite it (`FREQ-14`, `UC-15`, `§4.13.1`) —
keep those references when editing, and consult `_srs_extracted.txt` (plain-text dump of
`SRS.docx`) when a requirement's intent is unclear.

## Commands

**Full stack (Docker)** — Postgres, Redis, API, Celery worker/beat, Vite dev server:

```bash
cp backend/.env.example backend/.env
docker compose up --build
docker compose exec api python manage.py seed_demo
```

API `:8000` (Swagger at `/api/docs/`, health at `/api/health/`), SPA `:5173`.

**Backend, no Docker/Postgres/Redis** — `config/settings/local_run` = dev settings + SQLite
(`backend/local_run.sqlite3`) + LocMemCache, and a CORS regex accepting any localhost port:

```bash
cd backend
python manage.py migrate      --settings=config.settings.local_run
python manage.py seed_demo --flush --settings=config.settings.local_run
python manage.py runserver 127.0.0.1:8000 --noreload --settings=config.settings.local_run
```

**Frontend:** `cd frontend && npm run dev` (`npm run build` to bundle). Point
`frontend/.env` → `VITE_API_BASE_URL=http://localhost:<backend port>/api/v1`.

**Checks** (there is no test suite — `manage.py test` collects nothing, and no pytest config
exists; verify changes with these plus a manual pass through the SPA):

```bash
cd backend
python -m compileall -q apps config manage.py
python manage.py check
python manage.py makemigrations --check --dry-run   # fail = you changed a model without a migration
python manage.py seed_demo                          # re-run after --flush proves idempotency
```

`npm run lint` is declared in `package.json` but eslint is neither installed nor configured — it
will fail; don't treat it as a gate.

**Local-run gotcha:** a `runserver` started as a background process keeps holding its port after
the wrapper is killed, serving *stale* code. After a backend change, start on a fresh port and
update `frontend/.env` to match.

## Architecture

### Multi-tenant isolation is the backbone

`apps/common/tenant_context.py` holds the active tenant in a `contextvars.ContextVar`. Two things
bind it: `CookieJWTAuthentication` (`apps/accounts/authentication.py`) for API requests, and
`TenantContextMiddleware` for session requests (admin); the middleware also clears it after every
response so WSGI thread reuse can't leak tenants.

`TenantAwareModel` (`apps/common/models.py`) gives every tenant-owned table a non-nullable
`tenant` FK, auto-filled from context on `save()`, plus a `row_version`. Its default manager
`objects` is a `TenantManager` that injects `tenant_id` on every query; `all_objects` is unscoped.

`TenantManager` returns an **empty** queryset when no tenant is bound. That is a deliberate
safety default, and it has one important consequence:

> A class-level `queryset = Model.objects.all()` on a viewset is evaluated at *import* time, when
> no tenant is bound, so it is permanently empty. `TenantScopedModelViewSet.get_queryset()`
> therefore rebuilds from `model.all_objects` and re-applies an explicit `tenant_id` filter.
> Any new viewset must inherit that base (or do the same) rather than relying on `self.queryset`.

`bypass_tenant_scope()` is the single sanctioned escape hatch — Super Admin, migrations,
`seed_demo`, and the audit/notification writers that must persist rows for another tenant.

### Cross-tenant collaboration is explicit, never implicit

Only a handful of objects cross tenant boundaries: `Project` (owner tenant + `contractor_tenant`
+ `consultant_tenant`), the bidding chain (`Bid`/`BidProposal`/`Contract`), and
`PaymentCertificate`. These are served by `visible_*_for(user)` functions in the owning app's
`services.py`, which start from `all_objects` and apply an explicit `Q(...)` rule per tenant type
(`apps/projects/services.py`, `apps/bidding/services.py`, `apps/payments/services.py`).
Competitor isolation lives here too: a Client sees every proposal on its bids, a Contractor sees
only its own.

When a viewset covers a shared object, override `get_queryset()` to delegate to that service, and
guard writes with `assert_project_visible(user, project)`. Child entities of a shared Project
(Task, Milestone, ProgressUpdate, Expense, …) stay strictly tenant-isolated.

### Layering

```
models.py       state machines: transition_to() validated against *_TRANSITIONS in constants.py
services.py     business rules, cross-tenant visibility, quota checks, notify(), record_audit()
serializers.py  validation; tenant-scoped related fields
views.py        thin; declares RBAC and delegates to services
```

Business logic belongs in `services.py`, not views. Status changes go through a `transition/`
`@action` calling `transition_to()` — never assign `status` directly.

### RBAC

Nine roles in `apps/common/enums.py`, grouped by tenant type and validated for consistency in
`User.clean()`. Viewsets declare `role_permissions = {"create": {...}, "default": {...}}` (or a
flat `allowed_roles`), enforced by `RoleBasedAccessPermission`; Super Admin bypasses all checks.
The role list is mirrored in `frontend/src/utils/roles.js` — change both together.

### Error envelope

`apps/common/exceptions.py` normalises every failure to
`{"error": {"error_code", "message", "details?"}}` and defines the domain exceptions services
raise: `BusinessRuleError` (400), `TenantIsolationError` (403), `QuotaExceededError` (402),
`WorkflowError` / `ConcurrencyError` (409). Stack traces are logged, never returned. The SPA
unwraps this via `errorMessage()` in `frontend/src/lib/apiClient.js`, so keep the shape intact.

### Other cross-cutting mechanics

- **Optimistic concurrency** — `row_version` bumps on save; a PATCH/PUT carrying a stale
  `row_version` gets a 409 from `TenantScopedModelViewSet.perform_update`.
- **Plan quotas** — `apps/tenants/services.py` (`check_project_quota`, `check_user_quota`,
  `get_usage`); call the check in `perform_create` before saving.
- **Subscription billing** — `apps/tenants/billing.py`. `start_plan_change()` is the single
  entry point behind `POST /tenants/subscribe/`: the Free tier applies immediately, a paid plan
  returns a Chapa `checkout_url` and activates only once `verify_chapa_payment()` confirms the
  charge against the stored `ChapaTransaction` (amount + currency re-checked; idempotent, so
  Chapa's callback and the SPA's return-verify can race safely). `provider=manual` on a paid
  plan is refused unless the caller is Super Admin — that path was a free upgrade. Chapa
  authorises **both** initialize and verify with the *secret* key (`CHASECK…`); the public key
  (`CHAPUBK…`) is inline-widget-only and 401s on both, so all calls stay server-side.
- **Audit + notifications** — `record_audit()` and `notify()` are best-effort by design: they
  swallow exceptions and log, so they can never break the request they annotate.
- **Auth** — email-only login, single-step (no OTP on sign-in). JWTs ride in HTTP-only cookies
  (`wcpms_access` / `wcpms_refresh`); the Bearer header still works for API clients. OTP
  (`apps/accounts/otp.py`) guards **sign-up** and **password reset** only, is cache-backed (no
  model/migration), stores only a salted hash, and echoes `dev_code` in responses **only** under
  `DEBUG`. Signup defers account creation until the code is verified, then re-runs
  `RegisterSerializer` on the stashed payload before committing tenant + admin + Free plan.
- **Settings** — `base` → `dev` → `local_run`, plus `prod`. All config via `django-environ`;
  `backend/.env` is read automatically and git-ignored.
- **Recommendations** — the engine (`apps/recommendations/`) covers the four SRS domains
  (budgets, materials, suppliers, workforce) plus overspend and quota nudges, in the two
  phases of SRS §6.3. Phase 1 rule-based heuristics always run. Phase 2 (`similarity.py`) is
  a dependency-free nearest-neighbour search that auto-activates once
  `PHASE2_MIN_COMPLETED_PROJECTS` (50) completed projects exist and otherwise falls back to
  the Phase 1 average, so callers never branch on the regime. All thresholds live in
  `constants.py`. Supplier recommendations read the `supplier`/`unit_cost` columns on
  `MaterialMovement` stock-in rows — that table *is* the price history. Cards share one shape
  (`services._rec`), rendered by `frontend/src/components/ui/RecommendationCard.jsx`; the
  `RecommendationType` list is mirrored there, so change both together. The LLM layer in
  `ai.py` is **additive commentary, not Phase 2**: cached per tenant *and per provider/model*,
  aggregate-only (no PII), and silently returns nothing when no key is set or the call fails.
  Never put it on the critical path. Two providers are supported, picked by whichever key is
  configured — `GEMINI_API_KEY` (preferred; called over plain HTTPS from the stdlib, so it needs
  no extra package) or `OPENAI_API_KEY` (requires `pip install openai`, which is *not* in
  `requirements.txt`). Gemini's flash models spend output budget on internal reasoning before
  emitting JSON, so `_GEMINI_MAX_OUTPUT_TOKENS` is deliberately generous — a tight cap truncates
  the JSON mid-object and it silently fails to parse.

### Frontend

Routing in `src/App.jsx` — public pages, then everything else behind `ProtectedRoute` +
`AppLayout`. Each `src/api/<domain>.js` module exports TanStack Query hooks (`useProjects`,
`useCreateProject`, …) wrapping the shared axios instance; components never call axios directly.
`apiClient.js` handles silent refresh on 401 with a single-flight queue, and redirects to
`/login` only from protected routes. `AuthContext` resolves the session by probing `/auth/me/`
on mount. Tailwind carries the design tokens (`brand`, `gold`, `status.*`) — reuse them instead
of raw hex, and the OTP email template in `otp.py` deliberately mirrors the same palette.

## Adding a tenant-owned resource

1. Model extends `TenantAwareModel`; add a `UniqueConstraint(fields=["tenant", ...])` for
   per-tenant uniqueness and a `("tenant", ...)` index for the common filter.
2. Non-trivial rules → `services.py`; state machines → `*_TRANSITIONS` in `constants.py`.
3. Viewset extends `TenantScopedModelViewSet`, sets `serializer_class`, `queryset`,
   `audit_entity`, `role_permissions`, and `filterset_fields`/`search_fields`/`ordering_fields`.
4. Register on a `DefaultRouter` in the app's `urls.py`; mount under `/api/v1/<app>/` in
   `config/urls.py` (note the convention of registering the "root" viewset last with `""`).
5. `makemigrations`, then extend `seed_demo` so the demo dataset still exercises the feature.
6. Add the matching hooks in `frontend/src/api/` and wire the page.
