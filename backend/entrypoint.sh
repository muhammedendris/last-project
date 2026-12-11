#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Container entrypoint: wait for Postgres, run migrations, then exec the CMD.
# ---------------------------------------------------------------------------
set -e

echo "Waiting for PostgreSQL..."
python - <<'PY'
import os, time, sys
import psycopg2
from urllib.parse import urlparse

url = urlparse(os.environ.get("DATABASE_URL", "postgres://wcpms:wcpms@db:5432/wcpms"))
for attempt in range(30):
    try:
        psycopg2.connect(
            dbname=url.path.lstrip("/"),
            user=url.username,
            password=url.password,
            host=url.hostname,
            port=url.port or 5432,
        ).close()
        print("PostgreSQL is up.")
        sys.exit(0)
    except Exception as exc:  # noqa: BLE001
        print(f"  ...not ready yet ({attempt + 1}/30): {exc}")
        time.sleep(2)
print("PostgreSQL did not become available in time.", file=sys.stderr)
sys.exit(1)
PY

echo "Applying database migrations..."
python manage.py migrate --noinput
python manage.py bootstrap_superadmin
export _WCPMS_ADMIN_BOOTSTRAPPED=1

echo "Collecting static files..."
python manage.py collectstatic --noinput || true

exec "$@"
