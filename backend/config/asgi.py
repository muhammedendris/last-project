"""ASGI config for WCPMS."""
from django.core.asgi import get_asgi_application

from django_runtime import configure_django_settings

configure_django_settings()

application = get_asgi_application()
