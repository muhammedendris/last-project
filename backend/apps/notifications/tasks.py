from celery import shared_task
from .services import remind_milestones


@shared_task(autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3})
def send_milestone_reminders():
    return remind_milestones()
