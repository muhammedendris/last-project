import os


def configure_django_settings():
    default = "config.settings.prod" if os.environ.get("RENDER") == "true" else "config.settings.dev"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", default)
