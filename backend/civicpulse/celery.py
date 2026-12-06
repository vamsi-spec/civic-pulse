"""
Celery: the job queue (production phase P6). Replaces the single APScheduler worker when REDIS_URL is set.

    celery -A civicpulse worker -l info      runs tasks (start several for more capacity)
    celery -A civicpulse beat -l info        puts scheduled tasks on the queue (run exactly one)

The schedule is CELERY_BEAT_SCHEDULE in settings; the tasks are in apps/core/tasks.py.
"""

import os

from celery import Celery
from celery.signals import worker_ready

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "civicpulse.settings.dev")

app = Celery("civicpulse")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks(["apps.core"])


@worker_ready.connect
def first_runs(sender=None, **kwargs):
    """When a worker starts: run the jobs that have never run (hotspots, forecasts, ML), once for the whole city."""
    from apps.core.tasks import bootstrap

    bootstrap.apply_async(countdown=10)
