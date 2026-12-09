"""WSGI config for WCPMS."""
from django.core.wsgi import get_wsgi_application

from django_runtime import configure_django_settings

configure_django_settings()

application = get_wsgi_application()
