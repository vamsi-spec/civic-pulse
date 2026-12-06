"""
Performance check (phase B8.2).

    python manage.py load_test                  # adds 50,000 test complaints, times the endpoints, removes them
    python manage.py load_test --keep           # leaves the test complaints in place (remove with --cleanup)
    python manage.py load_test --cleanup        # only removes earlier test complaints
    python manage.py load_test --complaints 0   # times the endpoints on the data as it is
    python manage.py load_test --complaints 200000 --keep   # phase P6 target: 2 lakh complaints, p95 under 500 ms

Test complaints are copies of the seeded ones, moved a little in space and spread over the last year.
Their codes start with LT- so they never mix with real ones. Results go to media/perf/.
"""

import json
import random
import statistics
import time
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.complaints.models import Complaint, StatusEvent
from apps.core import clock
from apps.core.datacache import bulk_changes

PREFIX = "LT-"
TARGET_MS = 500  # production phase P6: p95 under 500 ms for lists and dashboards
ENDPOINTS = [
    ("Complaint list, first page (25)", "/api/complaints/"),
    ("Complaint list, 1,000 rows", "/api/complaints/?page_size=1000"),
    ("Complaint list, filtered (ward 1, open)", "/api/complaints/?ward=1&status=open"),
    ("Complaint list, open, by priority (25)", "/api/complaints/?status=open&ordering=-priority_score"),
    ("Complaint list, search", "/api/complaints/?search=drain"),
    ("Map points (all complaints)", "/api/complaints/points/"),
    ("Map clusters, whole city (zoom 12)", "/api/complaints/clusters/?zoom=12"),
    ("Map clusters, one area (zoom 15)", "/api/complaints/clusters/?zoom=15&bbox=17.70,83.28,17.74,83.33"),
    ("KPIs", "/api/analytics/kpis/"),
    ("Monthly trend", "/api/analytics/trend/"),
    ("By category", "/api/analytics/by-category/"),
    ("By ward", "/api/analytics/by-ward/"),
    ("By department", "/api/analytics/by-department/"),
    ("Alerts", "/api/alerts/"),
    ("Hotspots", "/api/hotspots/"),
    ("Recommended actions", "/api/analytics/actions/"),
]
SKIP = {"id", "code", "group", "duplicate_of", "recurrence_of", "updated_at"}


class Command(BaseCommand):
    help = "Adds test complaints and measures how fast the main endpoints answer."

    def add_arguments(self, parser):
        parser.add_argument("--complaints", type=int, default=50_000)
        parser.add_argument("--repeat", type=int, default=20, help="Timed requests per endpoint (after the first)")
        parser.add_argument("--keep", action="store_true", help="Keep the test complaints afterwards")
        parser.add_argument("--cleanup", action="store_true", help="Only remove earlier test complaints")
        parser.add_argument("--seed", type=int, default=7)

    def handle(self, *args, **o):
        from apps.core.modes import DEMO_ONLY, is_production

        if is_production():  # it writes thousands of fake complaints; use a staging copy of the database instead
            raise CommandError(DEMO_ONLY)
        if o["cleanup"]:
            self.cleanup()
            return
        templates = list(Complaint.objects.exclude(code__startswith=PREFIX).filter(duplicate_of__isnull=True)[:5000])
        if not templates:
            raise CommandError("No complaints to copy. Run seed_demo first.")
        existing = Complaint.objects.filter(code__startswith=PREFIX).count()
        if o["complaints"] and existing:
            raise CommandError(f"{existing} test complaints are already present. Run load_test --cleanup first.")
        if o["complaints"]:
            with bulk_changes():
                self.generate(templates, o["complaints"], random.Random(o["seed"]))
        try:
            results = self.measure(o["repeat"])
        finally:
            if o["complaints"] and not o["keep"]:
                self.cleanup()
        self.report(results)

    # ------------------------------------------------------------------ data
    def generate(self, templates, n, rnd):
        now = clock.now()
        fields = [f.attname for f in Complaint._meta.concrete_fields if f.name not in SKIP]
        start = time.perf_counter()
        made = 0
        while made < n:
            batch, events = [], []
            for i in range(made, min(n, made + 2000)):
                t = rnd.choice(templates)
                c = Complaint(**{f: getattr(t, f) for f in fields})
                c.code = f"{PREFIX}{i + 1:07d}"
                c.lat += rnd.uniform(-0.004, 0.004)
                c.lng += rnd.uniform(-0.004, 0.004)
                shift = c.created_at - (now - timedelta(days=rnd.uniform(0, 365)))
                c.created_at -= shift
                c.due_at -= shift
                c.resolved_at = c.resolved_at - shift if c.resolved_at else None
                c.closed_at = c.closed_at - shift if c.closed_at else None
                if c.status in Complaint.OPEN_STATUSES:
                    c.is_overdue = c.due_at < now
                c.report_count, c.is_synthetic = 1, True
                batch.append(c)
            Complaint.objects.bulk_create(batch, batch_size=1000)
            for c in Complaint.objects.filter(code__in=[b.code for b in batch]).only("id", "created_at",
                                                                                    "citizen_name"):
                events.append(StatusEvent(complaint=c, status="Submitted", at=c.created_at, by_name=c.citizen_name,
                                          note="Load test"))
            StatusEvent.objects.bulk_create(events, batch_size=2000)
            made += len(batch)
            self.stdout.write(f"  {made:,} / {n:,} test complaints", ending="\r")
        self.stdout.write(f"\nAdded {n:,} test complaints in {time.perf_counter() - start:.1f} s.")

    def cleanup(self):
        with bulk_changes():
            self._cleanup()

    def _cleanup(self):
        qs = Complaint.objects.filter(code__startswith=PREFIX)
        n = qs.count()
        start = time.perf_counter()
        ids = list(qs.values_list("id", flat=True))
        for i in range(0, len(ids), 5000):
            Complaint.objects.filter(id__in=ids[i:i + 5000]).delete()
        self.stdout.write(f"Removed {n:,} test complaints in {time.perf_counter() - start:.1f} s.")

    # ------------------------------------------------------------------ timing
    def measure(self, repeat):
        user = User.objects.filter(role="commissioner", is_active=True).first() or \
            User.objects.filter(role="admin", is_active=True).first()
        if user is None:
            raise CommandError("Needs a commissioner or admin account (seed_demo creates one).")
        client = APIClient()
        client.force_authenticate(user)
        host = next((h for h in settings.ALLOWED_HOSTS if h not in ("*", "") and not h.startswith(".")), "localhost")
        total = Complaint.objects.count()
        self.stdout.write(f"Timing {len(ENDPOINTS)} endpoints on {total:,} complaints as {user.role} "
                          f"({repeat} requests each after a warm-up)…")
        out = []
        for label, url in ENDPOINTS:
            t0 = time.perf_counter()
            res = client.get(url, HTTP_HOST=host)  # first request: nothing cached yet
            first = (time.perf_counter() - t0) * 1000
            if res.status_code != 200:
                out.append({"endpoint": label, "url": url, "error": res.status_code})
                continue
            times = []
            for _ in range(repeat):
                with CaptureQueriesContext(connection) as q:
                    t0 = time.perf_counter()
                    res = client.get(url, HTTP_HOST=host)
                    times.append((time.perf_counter() - t0) * 1000)
            times.sort()
            p95 = times[min(len(times) - 1, int(round(0.95 * (len(times) - 1))))]
            out.append({"endpoint": label, "url": url, "firstMs": round(first, 1),
                        "medianMs": round(statistics.median(times), 1), "p95Ms": round(p95, 1),
                        "maxMs": round(max(times), 1), "queries": len(q.captured_queries),
                        "kb": round(len(res.content) / 1024, 1)})
        return {"complaints": total, "at": clock.now().isoformat(), "database": connection.vendor,
                "results": out}

    def report(self, data):
        rows = data["results"]
        lines = [f"Load test on {data['complaints']:,} complaints (target: p95 under {TARGET_MS} ms)", "",
                 "| Endpoint | First (ms) | Median (ms) | p95 (ms) | DB queries | Size (KB) |",
                 "|---|---|---|---|---|---|"]
        for r in rows:
            if "error" in r:
                lines.append(f"| {r['endpoint']} | HTTP {r['error']} | | | |")
            else:
                flag = " ⚠" if r["p95Ms"] > TARGET_MS else ""
                lines.append(f"| {r['endpoint']} | {r['firstMs']} | {r['medianMs']} | {r['p95Ms']}{flag} | "
                             f"{r['queries']} | {r['kb']} |")
        slow = [r["endpoint"] for r in rows if r.get("p95Ms", 0) > TARGET_MS]
        lines += ["", f"All endpoints meet the target (p95 under {TARGET_MS} ms)." if not slow
                  else f"Over {TARGET_MS} ms at p95: {', '.join(slow)}",
                  "(\"First\" is the request that fills the cache; the map now uses clusters, not all points.)"]
        text = "\n".join(lines)
        folder = settings.MEDIA_ROOT / "perf"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"load_test_{data['complaints']}.json").write_text(json.dumps(data, indent=2))
        (folder / f"load_test_{data['complaints']}.md").write_text(text + "\n")
        self.stdout.write("\n" + text + f"\n\nSaved to media/perf/load_test_{data['complaints']}.md")
