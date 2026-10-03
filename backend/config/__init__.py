"""Config package initialiser.

Ensures the Celery app is imported when Django starts so that the
``@shared_task`` decorator can use the default app, and exposes it as
``celery_app`` at the project level.
"""
from .celery import app as celery_app

__all__ = ("celery_app",)
