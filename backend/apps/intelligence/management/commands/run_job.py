"""python manage.py run_job overdue|escalation|report|priority|hotspots|forecasts|ml|all"""

import json

from django.core.management.base import BaseCommand

from apps.forecasting import ml
from apps.forecasting.jobs import run_forecasts
from apps.analytics.reports import monthly_report
from apps.complaints.workflow import escalate_overdue
from apps.intelligence import jobs
from apps.notifications.outbox import daily_digest, deliver_pending

JOBS = ["overdue", "escalation", "report", "outbox", "digest", "priority", "hotspots", "forecasts", "ml", "all"]


class Command(BaseCommand):
    help = "Run a background job now: " + ", ".join(JOBS[:-1]) + " or all."

    def add_arguments(self, parser):
        parser.add_argument("job", choices=JOBS)

    def handle(self, *args, job, **opts):
        if job in ("overdue", "all"):
            self.stdout.write(f"overdue  {jobs.scan_overdue()}")
        if job in ("escalation", "all"):
            self.stdout.write(f"escalation {escalate_overdue()}")
        if job == "report":  # not part of "all": it emails the commissioner
            self.stdout.write(f"report   {monthly_report()}")
        if job in ("outbox", "all"):
            self.stdout.write(f"outbox   {deliver_pending()}")
        if job == "digest":  # not part of "all": it emails staff
            self.stdout.write(f"digest   {daily_digest()}")
        if job in ("priority", "all"):
            self.stdout.write(f"priority {jobs.recompute_priorities()} complaints re-scored")
        if job in ("hotspots", "all"):
            run = jobs.run_hotspots()
            self.stdout.write(f"hotspots {run.hotspots.count()} clusters\n" + json.dumps(run.metrics, indent=2))
        if job in ("forecasts", "all"):
            run = run_forecasts()
            msg = "skipped (not enough weeks of data)" if run is None else (
                f"{len(run.payload['wards'])} wards in {run.duration_s}s, models {run.payload['modelByHorizon']}")
            self.stdout.write(f"forecasts {msg}")
        if job in ("ml", "all"):
            clf, risk = ml.train_classifier(), ml.train_sla_risk()
            self.stdout.write(f"ml       classifier {clf.metrics['models'][-1]['external']} · deadline risk "
                              f"{next(m for m in risk.metrics['models'] if m.get('selected'))}")
