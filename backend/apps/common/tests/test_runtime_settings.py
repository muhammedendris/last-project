import os
import sys
from pathlib import Path
from runpy import run_path
from unittest import TestCase
from unittest.mock import patch

from django_runtime import bootstrap_render_superadmin, configure_django_settings


class RuntimeSettingsTests(TestCase):
    def test_defaults_and_explicit_override(self):
        cases = (
            ({}, "config.settings.dev"),
            ({"RENDER": "true"}, "config.settings.prod"),
            ({"RENDER": "true", "DJANGO_SETTINGS_MODULE": "config.settings.local_run"}, "config.settings.local_run"),
        )
        for environment, expected in cases:
            with self.subTest(environment=environment), patch.dict(os.environ, environment, clear=True):
                configure_django_settings()
                self.assertEqual(os.environ["DJANGO_SETTINGS_MODULE"], expected)

    @patch("subprocess.run")
    def test_native_render_launches_bootstrap_from_either_gunicorn_config(self, run):
        backend = Path(__file__).resolve().parents[3]
        for directory in (backend.parent, backend):
            with self.subTest(directory=directory), patch.dict(os.environ, {"RENDER": "true"}, clear=True):
                with patch.object(sys, "path", [str(directory), *sys.path]):
                    config = run_path(str(directory / "gunicorn.conf.py"))
                config["on_starting"](None)
                run.assert_called_once_with([sys.executable, "manage.py", "bootstrap_superadmin"], cwd=backend, check=True)
                run.reset_mock()

    @patch("subprocess.run")
    def test_skips_non_render_and_already_bootstrapped_containers(self, run):
        for environment in ({}, {"RENDER": "true", "_WCPMS_ADMIN_BOOTSTRAPPED": "1"}):
            with self.subTest(environment=environment), patch.dict(os.environ, environment, clear=True):
                bootstrap_render_superadmin(None)
                run.assert_not_called()
