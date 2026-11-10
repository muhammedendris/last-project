"""Development settings — verbose, with SMTP when credentials are configured."""
from .base import *  # noqa: F401,F403
from .base import REST_FRAMEWORK, env

DEBUG = True

# Browsable API is handy during development.
REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = (
    "rest_framework.renderers.JSONRenderer",
    "rest_framework.renderers.BrowsableAPIRenderer",
)

EMAIL_BACKEND = env(
    "EMAIL_BACKEND",
    default=("django.core.mail.backends.smtp.EmailBackend" if EMAIL_HOST_USER
             else "django.core.mail.backends.console.EmailBackend"),
)

# Allow any localhost origin during development.
CORS_ALLOW_ALL_ORIGINS = False  # keep False so cookies/credentials work correctly

# Eager Celery execution is opt-in; leave async by default so devs test the
# real broker path. Set CELERY_TASK_ALWAYS_EAGER=True in the env to run inline.
