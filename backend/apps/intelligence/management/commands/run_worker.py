"""
The worker container runs this: a scheduler that keeps alerts, priorities and hotspots up to date.

    overdue scan       every 15 minutes
    escalation ladder  every 15 minutes (after the overdue scan)
    send SMS / email   every minute (outbox, with retries)
    staff digest       every day at 08:00
    monthly SLA report 1st of each month at 06:00, emailed to the commissioner
    priority re-rank   every hour
    hotspot detection  every night at 02:00 (and once at start-up if none has run yet)
    forecasts          every Monday at 03:00 (and once at start-up if none exists yet)
    ML models          every Monday at 03:30 (and once at start-up if none exists yet)
"""

import logging
import time

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections, connection
from django.db.utils import OperationalError, ProgrammingError

from apps.forecasting import ml
from apps.forecasting.jobs import run_forecasts
from apps.forecasting.models import ForecastRun, ModelVersion
from apps.analytics.reports import monthly_report
from apps.complaints.workflow import escalate_overdue
from apps.intelligence import jobs
from apps.notifications.outbox import daily_digest, deliver_pending

log = logging.getLogger("civicpulse.worker")


def safe(name, fn):
    def run():
        close_old_connections()
        started = time.monotonic()
        try:
            result = fn()
            log.info("%s done in %.1fs: %s", name, time.monotonic() - started, result)
        except Exception:
            log.exception("%s failed", name)
        finally:
            close_old_connections()

    run.__name__ = name
    return run


def quiet(name, fn):
    """Like safe(), but logs only when something was sent or failed (the outbox runs every minute)."""
    def run():
        close_old_connections()
        try:
            result = fn()
            if result.get("sent") or result.get("failedAttempts"):
                log.info("%s: %s", name, result)
        except Exception:
            log.exception("%s failed", name)
        finally:
            close_old_connections()

    run.__name__ = name
    return run


def _in(minutes):
    from datetime import datetime, timedelta

    return datetime.now() + timedelta(minutes=minutes)


def first_hotspots():
    from apps.intelligence.models import HotspotRun

    if not HotspotRun.objects.filter(is_ground_truth=False).exists():
        return jobs.run_hotspots().metrics
    return "skipped (a DBSCAN run already exists)"


def forecast_job():
    run = run_forecasts()
    return "skipped (not enough data)" if run is None else run.payload["modelByHorizon"]


def ml_job():
    return {"classifier": ml.train_classifier().id, "slaRisk": ml.train_sla_risk().id}


class Command(BaseCommand):
    help = "Run the background scheduler (overdue scan, priority re-rank, nightly hotspots)."

    def handle(self, *args, **opts):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
        self.wait_for_database()
        sched = BlockingScheduler(timezone=settings.TIME_ZONE)
        sched.add_job(safe("overdue", jobs.scan_overdue), IntervalTrigger(minutes=15))
        sched.add_job(safe("escalation", escalate_overdue), IntervalTrigger(minutes=15, start_date=_in(2)))
        sched.add_job(safe("monthly report", monthly_report), CronTrigger(day=1, hour=6, minute=0))
        sched.add_job(quiet("outbox", deliver_pending), IntervalTrigger(minutes=1))
        sched.add_job(safe("daily digest", daily_digest), CronTrigger(hour=8, minute=0))
        sched.add_job(safe("priority", jobs.recompute_priorities), IntervalTrigger(hours=1))
        sched.add_job(safe("hotspots", lambda: jobs.run_hotspots().metrics), CronTrigger(hour=2, minute=0))
        sched.add_job(safe("forecasts", forecast_job), CronTrigger(day_of_week="mon", hour=3, minute=0))
        sched.add_job(safe("ml", ml_job), CronTrigger(day_of_week="mon", hour=3, minute=30))
        safe("overdue", jobs.scan_overdue)()
        safe("escalation", escalate_overdue)()
        safe("first hotspots", first_hotspots)()
        if not ForecastRun.objects.exists():
            safe("first forecasts", forecast_job)()
        if not ModelVersion.objects.filter(kind__in=["classifier", "sla_risk"]).exists():
            safe("first ML models", ml_job)()
        log.info("worker started: %s", ", ".join(j.name for j in sched.get_jobs()))
        sched.start()

    def wait_for_database(self):
        """The backend container runs migrations; wait until the tables exist."""
        for _ in range(60):
            try:
                close_old_connections()
                with connection.cursor() as cur:
                    cur.execute("SELECT 1 FROM intelligence_hotspotrun LIMIT 1")
                return
            except (OperationalError, ProgrammingError):
                log.info("waiting for the database and migrations...")
                time.sleep(5)
        raise SystemExit("Database not ready after 5 minutes.")
