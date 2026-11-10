"""Celery application bootstrap for WCPMS.

Background workers handle long-running, asynchronous work (report
aggregation, notification fan-out, recommendation recomputation) so the
synchronous REST API stays responsive, as described in SRS §4.12.2.
"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("wcpms")

# All Celery configuration keys are namespaced with "CELERY_" in Django settings.
app.config_from_object("django.conf:settings", namespace="CELERY")

# Auto-discover tasks.py modules in every installed app.
app.autodiscover_tasks()
app.conf.beat_schedule = {
    **(app.conf.beat_schedule or {}),
    "milestone-reminders": {"task": "apps.notifications.tasks.send_milestone_reminders", "schedule": 3600.0},
}


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    """Trivial task used to confirm the worker is wired up correctly."""
    print(f"Request: {self.request!r}")
