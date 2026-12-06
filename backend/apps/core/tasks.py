"""
Background tasks (production phase P6). Each scheduled job is a Celery task that:
  - retries with back-off when it fails (database restart, network blip),
  - holds a lock while it runs, so a slow run is never started twice (two workers, or beat firing again),
  - records when it last ran and how it went (shown by /api/health/jobs/).

The jobs themselves are the same functions the old APScheduler worker called.
"""

import logging
import time
from functools import wraps

from celery import shared_task
from django.core.cache import cache
from django.utils import timezone

log = logging.getLogger("civicpulse.tasks")
LOCK_S = {"hotspots": 3600, "forecasts": 3 * 3600, "ml": 3 * 3600}  # longest a job may hold its lock
STATUS_KEY = "civicpulse:job:{}"


def job(name, *, retries=3):
    """Turn a function into a locked, retried, recorded Celery task called `civicpulse.<name>`."""
    def wrap(fn):
        @shared_task(name=f"civicpulse.{name}", bind=True, max_retries=retries, acks_late=True)
        @wraps(fn)
        def task(self, *args, **kwargs):
            lock = f"civicpulse:lock:{name}"
            if not cache.add(lock, self.request.id or "local", LOCK_S.get(name, 900)):
                log.info("%s skipped: the previous run is still going", name)
                return {"skipped": "already running"}
            started = time.monotonic()
            try:
                result = fn(*args, **kwargs)
                record(name, "ok", result, time.monotonic() - started)
                return result
            except Exception as exc:
                record(name, "failed", repr(exc)[:300], time.monotonic() - started)
                if self.request.called_directly:
                    raise
                cache.delete(lock)  # free it before the retry is queued (in tests the retry runs at once)
                raise self.retry(exc=exc, countdown=min(60 * 2 ** self.request.retries, 1800)) from exc
            finally:
                cache.delete(lock)
        return task
    return wrap


def record(name, status, result, seconds):
    cache.set(STATUS_KEY.format(name), {"status": status, "at": timezone.now().isoformat(),
                                        "seconds": round(seconds, 1), "result": _short(result)}, 14 * 86400)


def _short(result):
    if isinstance(result, dict):
        return {k: v for k, v in list(result.items())[:8]}
    return str(result)[:200]


def last_runs():
    return {name: cache.get(STATUS_KEY.format(name)) for name in JOB_NAMES}


# ---------------------------------------------------------------- the jobs
@job("overdue")
def overdue():
    from apps.intelligence.jobs import scan_overdue

    return scan_overdue()


@job("escalation")
def escalation():
    from apps.complaints.workflow import escalate_overdue

    return escalate_overdue()


@job("priority")
def priority():
    from apps.intelligence.jobs import recompute_priorities

    return {"rescored": recompute_priorities()}


@job("hotspots")
def hotspots():
    from apps.intelligence.jobs import run_hotspots

    return run_hotspots().metrics


@job("forecasts")
def forecasts():
    from apps.forecasting.jobs import run_forecasts

    run = run_forecasts()
    return "skipped (not enough data)" if run is None else run.payload["modelByHorizon"]


@job("ml")
def ml():
    from apps.forecasting import ml as models

    return {"classifier": models.train_classifier().id, "slaRisk": models.train_sla_risk().id}


@job("monthly_report", retries=5)
def monthly_report():
    from apps.analytics.reports import monthly_report as run

    return run()


@job("outbox", retries=0)  # the outbox keeps its own per-message retries
def outbox():
    from apps.notifications.outbox import deliver_pending

    return deliver_pending()


@job("digest", retries=5)
def digest():
    from apps.notifications.outbox import daily_digest

    return daily_digest()


@job("audit_check")
def audit_check():
    """Phase P7: verify the audit log's hash chain every night and log the newest hash as an anchor."""
    from apps.core.audit_chain import nightly_check

    return nightly_check()


@job("retention")
def retention():
    """Phase P7 (DPDP Act s.8(7)): remove personal details that are no longer needed."""
    from apps.privacy.services import retention_job

    return retention_job()


@job("accounts")
def accounts():
    """Auth plan A6: switch off unused staff accounts (after a warning), tidy old sessions and codes."""
    from apps.accounts.lifecycle import daily

    return daily()


@job("access_review")
def access_review():
    """Auth plan A6: monthly reminder that the access review is ready for the department heads."""
    from apps.accounts.lifecycle import monthly_review_ready

    return monthly_review_ready()


@shared_task(name="civicpulse.deliver_message", ignore_result=True)
def deliver_message(message_id):
    """Send one SMS/email straight after it is queued (the minute-by-minute outbox job is the safety net)."""
    from apps.notifications.outbox import deliver_one

    return deliver_one(message_id)


@shared_task(name="civicpulse.bootstrap", bind=True, max_retries=20)
def bootstrap(self):
    """First start of a new installation: run the jobs that have no results yet (waits for migrations)."""
    if not cache.add("civicpulse:lock:bootstrap", 1, 3600):
        return "another worker is doing it"
    try:
        from apps.forecasting.models import ForecastRun, ModelVersion
        from apps.intelligence.models import HotspotRun

        queued = ["overdue", "escalation"]
        overdue.delay()
        escalation.delay()
        if not HotspotRun.objects.filter(is_ground_truth=False).exists():
            hotspots.delay()
            queued.append("hotspots")
        if not ForecastRun.objects.exists():
            forecasts.delay()
            queued.append("forecasts")
        if not ModelVersion.objects.filter(kind__in=["classifier", "sla_risk"]).exists():
            ml.delay()
            queued.append("ml")
        return {"queued": queued}
    except Exception as exc:  # tables not there yet: the backend is still migrating
        cache.delete("civicpulse:lock:bootstrap")
        raise self.retry(exc=exc, countdown=30) from exc


JOB_NAMES = ["overdue", "escalation", "priority", "hotspots", "forecasts", "ml", "monthly_report", "outbox", "digest",
             "audit_check", "retention", "accounts", "access_review"]
