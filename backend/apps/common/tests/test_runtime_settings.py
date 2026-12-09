import os
from unittest import TestCase
from unittest.mock import patch

from django_runtime import configure_django_settings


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
