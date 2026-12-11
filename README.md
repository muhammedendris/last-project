# WCPMS — Web-Based Construction Project Management System

A multi-tenant SaaS for managing construction projects across the three parties
to a build — the **Client (owner)**, the **Contractor**, and the **Consultant**.
It covers projects & tasks, budgets & expenses, materials & stock, workforce &
attendance, a bid → contract → project workflow, documents, notifications,
subscription billing, and a recommendation engine with an optional.
**AI-insights** layer.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Django 5 · Django REST Framework · drf-spectacular (OpenAPI) |
| Auth | JWT in HTTP-only cookies (SimpleJWT), email-based login |
| Database | PostgreSQL |
| Cache / queue | Redis · Celery (worker + beat) |
| Payments | Stripe · Chapa |
| AI insights | OpenAI (optional) |
| Frontend | React 18 · Vite · Tailwind CSS · TanStack Query |

## Architecture at a glance

- **Multi-tenancy.** A `Tenant` is a subscribing organisation. Almost every
  table carries a `tenant` FK, and a request-scoped tenant context
  (`apps/common/tenant_context.py`) drives a manager that auto-filters every
  query — so data cannot leak across tenants even if a view forgets to scope.
  System code (migrations, the seed command, the Super Admin) opts out via the
  single sanctioned escape hatch, `bypass_tenant_scope()`.
- **Plan-based quotas.** Each tenant has a subscription (`Free`, `Standard`,
  `Professional`, `Enterprise`) with metered limits on projects, users and
  storage (`apps/tenants`).
- **Cross-tenant collaboration.** Bids and projects are the only objects that
  cross tenant boundaries — a Client's bid is visible to Contractors, and an
  awarded project is shared with the winning Contractor and the Consultant.
- **Apps:** `accounts`, `tenants`, `projects`, `budget`, `workforce`,
  `materials`, `documents`, `notifications`, `bidding`, `payments`, `reports`,
  `recommendations`, `audit`, plus shared `common`.

## Quick start (Docker)

The fastest path — brings up Postgres, Redis, the API, Celery worker/beat and
the React dev server.

```bash
cp backend/.env.example backend/.env          # adjust if needed
docker compose up --build
# in another terminal, load demo data:
docker compose exec api python manage.py seed_demo
```

| Service | URL |
|---|---|
| API | http://localhost:8000/ |
| Swagger UI | http://localhost:8000/api/docs/ |
| OpenAPI schema | http://localhost:8000/api/schema/ |
| Health check | http://localhost:8000/api/health/ |
| Frontend (SPA) | http://localhost:5173/ |

## Local development (no Docker)

Requires Python 3.11+, Node 18+, and a running PostgreSQL and Redis (or point
`DATABASE_URL`/`REDIS_URL` at your own).

**Backend**

```bash
cd backend
python -m venv .venv && source .venv/Scripts/activate   # Windows
# source .venv/bin/activate                              # macOS / Linux
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

**Frontend**

```bash
cd frontend
npm install
cp .env.example .env        # VITE_API_BASE_URL defaults to the local API
npm run dev
```

## Render deployment: sign-in and signup cookies

For the SPA at `https://construction.takoeth.com` and the API on Render, set
these in the **backend web service** environment and redeploy:

```dotenv
DJANGO_SETTINGS_MODULE=config.settings.prod
ALLOWED_HOSTS=last-project-h42a.onrender.com
CORS_ALLOWED_ORIGINS=https://construction.takoeth.com
CSRF_TRUSTED_ORIGINS=https://construction.takoeth.com
FRONTEND_URL=https://construction.takoeth.com
```

Keep the existing production `SECRET_KEY`, database and Redis settings. Leave
`JWT_COOKIE_DOMAIN` unset: cookies belong to the API host. Use exact origins
without trailing slashes; retain any other intentionally allowed hosts/origins.
With no explicit `DJANGO_SETTINGS_MODULE`, Render defaults to production;
replace any explicit `config.settings.dev` or `config.settings.local_run` value.

The frontend build can keep `VITE_API_BASE_URL=https://last-project-h42a.onrender.com/api/v1`.
After redeployment, reload the frontend and inspect the **Network** tab:
`GET /api/v1/auth/csrf/` should set `csrftoken` with `SameSite=None; Secure`.
The following login/register POST should send both the cookie and `X-CSRFToken`.

**If the browser blocks third-party cookies**, those flags alone are not enough.
Add `api.takoeth.com` as a custom domain on the same Render service, create a
DNS `CNAME` for `api` pointing to `last-project-h42a.onrender.com`, and wait for
Render to verify the domain and issue its TLS certificate. Add `api.takoeth.com`
to `ALLOWED_HOSTS`, then rebuild and redeploy the frontend with
`VITE_API_BASE_URL=https://api.takoeth.com/api/v1`. Both hosts are now on the
same site; keep the frontend origin allowlists and host-only cookies unchanged.

### Create a production Super Admin

In **Render → backend web service → Environment**, set `SUPERADMIN_EMAIL` to an
address you control and `SUPERADMIN_PASSWORD` to a new, unique password from a
password manager. Set them as two separate variables. Never put these values
in Git, frontend settings, or the start command.

Deploy the updated **backend**. Docker runs the setup after migrations. On a
native Render service, the default Gunicorn config runs `bootstrap_superadmin`
before starting workers, whether Gunicorn is launched from the repo root or
from `backend`. Keep your migration step. For example, with `backend` as the
Render root directory:

```sh
python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind "0.0.0.0:$PORT"
```

In the backend's **Logs**, search for `Super Admin` on the latest deploy:

- **Created** or **ready**: sign in at `/login` using the configured email and
  password. After sign-in remove **both** variables; the account stays in the database.
- **Password mismatch**: the email already belongs to a Super Admin with a different
  password. Use **Forgot password?**, or run `python manage.py changepassword YOUR_ADMIN_EMAIL`
  in the backend's Render Shell. Changing an environment variable never resets an existing password.
- **Setup skipped** or **Set both**: set both variables on the backend web service,
  not the frontend, then redeploy. **Invalid Super Admin configuration** means the new
  account was not created; correct the indicated problem (for example, a password too similar to the email).
- **Different or disabled account**: no user was promoted or reactivated. Use a separate admin address.

If no setup line appears, check that the live deploy contains this change. For a custom
Gunicorn config or another server, run `python manage.py bootstrap_superadmin` after
migrations on the same backend. Never share passwords, environment dumps, or session cookies when troubleshooting.

## Email verification

Signup emails a six-digit code before creating the account. Signup, resend and
password reset all use the configured Django email backend.

**Brevo:** Verify a sender in Brevo and set `DEFAULT_FROM_EMAIL` to that address,
not the SMTP relay login. Prefer a sender on a domain you own and authenticate.
Choose **one** of the following configurations in the **backend web service**
environment. Never put keys in Git or the frontend. If a key has been shared,
revoke it in Brevo; use only a new key in the service that needs it.

**Render Free: use Brevo HTTPS.** Free web services block outbound SMTP on
ports 25, 465 and 587. Generate a Brevo **API key**, not an SMTP key, and set:

```dotenv
EMAIL_BACKEND=anymail.backends.brevo.EmailBackend
BREVO_API_KEY=<new Brevo API key>
DEFAULT_FROM_EMAIL=<sender verified in Brevo>
```

**Brevo SMTP where outbound port 587 is allowed:** Use the **SMTP login** and an
**SMTP key** from Brevo (not the API key or your account password):

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp-relay.brevo.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
EMAIL_HOST_USER=<Brevo SMTP login>
EMAIL_HOST_PASSWORD=<new Brevo SMTP key>
DEFAULT_FROM_EMAIL=<sender verified in Brevo>
```

Deploy the updated backend with its `requirements.txt` installed. Try signup
with an inbox you control, or select **Resend code** after the 30-second cooldown
if signup is still pending. Use the newest code. `delivered: true` means the
provider accepted the message; for inbox delivery, check Brevo's transactional
email logs and the recipient's spam folder. For `delivered: false`, check Render
logs for the SMTP or HTTP error. No frontend rebuild or migration is required.

**SMTP or local development.** Set `EMAIL_HOST_USER`
and `EMAIL_HOST_PASSWORD` in `backend/.env` to enable SMTP in both `dev` and
`local_run`. For Gmail, use a Google App Password with two-step verification
enabled; the defaults are `smtp.gmail.com`, port `465`, `EMAIL_USE_SSL=True`,
and `EMAIL_USE_TLS=False`. Port `587` uses `EMAIL_USE_SSL=False` and
`EMAIL_USE_TLS=True`. Set only one of SSL/TLS to true. A blank
`DEFAULT_FROM_EMAIL` uses the SMTP login address.

Restart the backend after changing `.env`. Without SMTP credentials, development
prints codes to the console and reports `delivered: false`; it does not send
email. Production honours the same SMTP settings. Check spam if the mail provider
accepts the message but it does not appear in the inbox.

## Demo data & logins

`seed_demo` creates an idempotent, multi-tenant demo scenario: a Client
(**Acme Developments**), a Contractor (**BuildRight Contractors**) and a
Consultant (**QualityFirst Consulting**), each with a user per role, plus a full
Client portfolio (projects, budgets, materials, workforce) and a worked example
of the bid → award → shared-project flow.

```bash
python manage.py seed_demo            # create/update demo data (safe to re-run)
python manage.py seed_demo --flush    # delete demo tenants first, then re-seed
```

All demo users share the password **`Demo1234!`** (override with `--password`):

| Email | Role | Tenant |
|---|---|---|
| `admin@wcpms.local` | Super Admin | — (platform) |
| `admin@acme.demo` | Client Admin | Acme (Client) |
| `procurement@acme.demo` | Procurement / Bid Manager | Acme (Client) |
| `finance@acme.demo` | Finance Controller | Acme (Client) |
| `viewer@acme.demo` | Client (view-only) | Acme (Client) |
| `admin@buildright.demo` | Contractor Admin | BuildRight (Contractor) |
| `pm@buildright.demo` | Contractor PM | BuildRight (Contractor) |
| `engineer@buildright.demo` | Site Engineer | BuildRight (Contractor) |
| `lead@qualityfirst.demo` | Consultant | QualityFirst (Consultant) |

## Environment variables

Backend config is read from the environment (12-factor) via `django-environ`;
see `backend/.env.example` for the full list. Key variables:

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | dev placeholder | Django secret key (**set in production**) |
| `DEBUG` | `False` | Debug mode |
| `DATABASE_URL` | local Postgres | DB connection (supports `sqlite:///…` for quick checks) |
| `REDIS_URL` | local Redis | Cache + Celery broker |
| `CORS_ALLOWED_ORIGINS` | localhost:5173 | SPA origins allowed to call the API |
| `STRIPE_SECRET_KEY` / `CHAPA_SECRET_KEY` | empty | Payment providers |
| `OPENAI_API_KEY` | empty | Enables AI insights (see below); **blank disables it** |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model used for insights |
| `OPENAI_TIMEOUT_SECONDS` | `12` | Per-request timeout for the OpenAI call |

> **Never commit real secrets.** `.env` is git-ignored; `.env.example` holds
> placeholders only.

## AI Insights (optional)

The **Recommendations** workspace page provides project, type and priority
filters, actionable cards and pagination. It includes category budget and
rest-day alerts, and refreshes after changes to operational data. See
[Recommendations](docs/recommendations.md) for rule thresholds, API filters and
validation. Optional AI commentary loads separately through the **AI insights**
filter so it does not delay the operational feed.

The recommendation engine (`GET /api/v1/recommendations/`) ships with rule-based
heuristics that always work. When `OPENAI_API_KEY` is set, an additional
**AI-insights** layer (`apps/recommendations/ai.py`) sends an **aggregate,
PII-free** snapshot of the tenant's portfolio (project counts, budget vs. spend,
low-stock and idle-workforce counts, plan usage) to OpenAI and surfaces a few
short, actionable insight cards alongside the rule-based ones.

It is designed to never get in the way:

- **Optional & graceful** — with no key (or if the `openai` package is missing,
  or the call errors/times out) it returns nothing and the endpoint falls back
  to rule-based recommendations. The LLM is never on the critical path.
- **Cached** — results are cached per tenant (Redis) to bound cost and latency.
- **Privacy-preserving** — only aggregate numbers are sent; no names, emails or
  document contents leave the system.

Enable it by setting `OPENAI_API_KEY` (and optionally `OPENAI_MODEL`) in the
environment / `.env`.

## Verification

A quick local check that needs neither Docker nor Postgres — it points
`DATABASE_URL` at SQLite and runs the migrations, the seed and the
recommendation path. With no `OPENAI_API_KEY` set, AI insights return nothing
and the rule-based recommendations are exercised.

```bash
cd backend
export DJANGO_SETTINGS_MODULE=config.settings.dev
export SECRET_KEY=verify-secret
export DATABASE_URL="sqlite:///verify.sqlite3"

python -m compileall -q apps config manage.py     # syntax check
python manage.py check                             # system checks
python manage.py makemigrations --check --dry-run  # no missing migrations
python manage.py migrate                           # build the schema
python manage.py seed_demo --flush                 # seed (prints a summary)
python manage.py seed_demo                          # re-run -> proves idempotency
```

PowerShell users set env vars with `$env:NAME = "value"` instead of `export`.

## API documentation

The [Super Admin guide](docs/super-admin.md) covers platform user administration,
subscription tier configuration, subscription tracking, audit search and system
status, with the corresponding SRS requirements and operational limits.

Interactive docs are served by drf-spectacular at **`/api/docs/`** (Swagger UI),
with the raw OpenAPI 3 schema at **`/api/schema/`**.
