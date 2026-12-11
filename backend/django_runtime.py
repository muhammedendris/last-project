import os
import subprocess
import sys
from pathlib import Path


def configure_django_settings():
    default = "config.settings.prod" if os.environ.get("RENDER") == "true" else "config.settings.dev"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", default)


def bootstrap_render_superadmin(_server):
    if os.environ.get("RENDER") != "true" or os.environ.get("_WCPMS_ADMIN_BOOTSTRAPPED") == "1":
        return
    subprocess.run(
        [sys.executable, "manage.py", "bootstrap_superadmin"],
        cwd=Path(__file__).resolve().parent, check=True,
    )
