"""
Load the demo website's data (civicpulse-frontend/public/data/*.json) into the database.

    python manage.py seed_demo            # first load
    python manage.py seed_demo --reset    # wipe demo data and load again

Every role gets a demo login: demo.<role>@civicpulse.in with the password from --password
(default Demo@1234). All other staff accounts from users.json get the same password.
"""

import json
import os
import time
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import CitizenProfile, User
from apps.accounts.security import normalize_phone
from apps.complaints.models import Complaint, Evidence, IssueGroup, StatusEvent
from apps.core import clock
from apps.core.models import AuditLog, Category, Department, SystemConfig
from apps.geo.models import Ward, WeatherDay
from apps.ingestion.models import ImportBatch, ImportRow
from apps.intelligence.models import Alert, DuplicateCandidate, Hotspot, HotspotRun, RecurrenceLink

# The six people shown on the demo's role picker get easy login emails.
PERSONAS = {
    "citizen": "Lakshmi Prasanna",
    "officer": "K. Ravi Teja",
    "field": "B. Suresh Kumar",
    "reviewer": "M. Anitha Devi",
    "commissioner": "Dr. S. Venkatesh",
    "admin": "P. Harsha Vardhan",
}
CITIZEN_PHONE = "+91 98480 12345"


def dt(value):
    """Parse the ISO timestamps used in the JSON files ('2025-11-08T01:40:55.811Z')."""
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class Command(BaseCommand):
    help = "Load the demo JSON data (wards, users, complaints, alerts, ...) into the database."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo data first")
        parser.add_argument("--data-dir", default=str(settings.DEMO_DATA_DIR), help="Folder with the demo JSON files")
        parser.add_argument("--password", default=os.environ.get("DEMO_PASSWORD", "Demo@1234"))

    # ------------------------------------------------------------------ helpers
    def read(self, name):
        path = self.data_dir / name
        if not path.exists():
            raise CommandError(f"{path} not found. Is the frontend data folder mounted at {self.data_dir}?")
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def step(self, label, count):
        self.stdout.write(f"  {label:<22} {count:>6}")

    # ------------------------------------------------------------------ main
    def handle(self, *args, **opts):
        from apps.core.modes import DEMO_ONLY, is_production

        if is_production():
            raise CommandError(DEMO_ONLY + " Load real master data with import_master_data instead.")
        self.data_dir = Path(opts["data_dir"])
        self.skipped = {}
        started = time.time()

        if Complaint.objects.exists() and not opts["reset"]:
            raise CommandError("Demo data is already loaded. Use --reset to wipe and reload it.")

        with transaction.atomic():
            if opts["reset"]:
                self.wipe()
            self.stdout.write(f"Loading demo data from {self.data_dir}")
            self.load_reference()
            self.load_users(opts["password"])
            self.load_complaints()
            self.load_intelligence()
            self.load_admin_records()

        clock.reset_cache()
        self.report()
        self.stdout.write(self.style.SUCCESS(f"Done in {time.time() - started:.1f}s"))

    # ------------------------------------------------------------------ wipe
    def wipe(self):
        self.stdout.write("Removing existing demo data...")
        for model in [
            AuditLog, ImportRow, ImportBatch, Hotspot, HotspotRun, RecurrenceLink, DuplicateCandidate, Alert,
            Evidence, StatusEvent,
        ]:
            model.objects.all().delete()
        Complaint.objects.update(duplicate_of=None, recurrence_of=None)
        Complaint.objects.all().delete()
        IssueGroup.objects.all().delete()
        User.objects.exclude(staff_code="").delete()  # seeded accounts only; your own superuser stays
        for model in [WeatherDay, Ward, Category, Department, SystemConfig]:
            model.objects.all().delete()

    # ------------------------------------------------------------------ reference data
    def load_reference(self):
        depts = self.read("departments.json")
        Department.objects.bulk_create(
            [Department(code=d["id"], name=d["name"], head_name=d.get("head", "")) for d in depts]
        )
        self.step("departments", len(depts))

        cats = self.read("categories.json")
        Category.objects.bulk_create(
            [
                Category(
                    code=c["id"], name=c["name"], department_id=c["dept"], severity=c["severity"],
                    sla_hours=c["slaHours"], is_safety=c.get("safety", False), color=c.get("color", "#888888"),
                )
                for c in cats
            ]
        )
        self.step("categories", len(cats))

        geo = self.read("wards.geojson")
        wards = []
        for f in geo["features"]:
            p = f["properties"]
            wards.append(
                Ward(
                    number=p.get("number", p["id"]), name=p["name"], zone=p.get("zone", ""),
                    population=p.get("population", 0), area_km2=p.get("areaKm2", 0), density=p.get("density", 0),
                    boundary=f["geometry"], population_estimated=bool(p.get("populationEstimated")),
                    lgd_code=str(p.get("lgdCode") or ""),
                )
            )
        Ward.objects.bulk_create(wards)
        self.step("wards", len(wards))
        self.load_ward_indicators()

        weather = self.read("weather.json")
        WeatherDay.objects.bulk_create(
            [
                WeatherDay(
                    date=date.fromisoformat(w["date"]), rainfall_mm=w.get("rainfallMm") or 0,
                    temp_max_c=w.get("tempMax"), humidity=w.get("humidity"),
                    is_forecast=w.get("forecast", False), source=w.get("source", ""),
                )
                for w in weather
            ]
        )
        self.step("weather days", len(weather))

        config = self.read("config.json")
        config.setdefault("duplicate", {}).setdefault("minScore", 0.40)  # tuned on this data (phase B4)
        SystemConfig.objects.create(key="default", data=config)
        meta = self.read("meta.json")
        meta.pop("counts", None)  # counts are computed live by /api/meta/
        meta["seededAt"] = timezone.now().isoformat()  # starts the demo clock (apps/core/clock.py)
        SystemConfig.objects.create(key="dataset_meta", data=meta)

    def load_ward_indicators(self):
        """Drainage coverage and road density per ward (outside indicators for the fairness analysis)."""
        path = self.data_dir / "equity.json"
        if not path.exists():
            return
        rows = {e["ward"]: e for e in self.read("equity.json").get("wards", [])}
        for w in Ward.objects.filter(number__in=rows):
            e = rows[w.number]
            w.drainage_coverage_pct = e.get("drainageCoveragePct")
            w.road_density_km_per_km2 = e.get("roadDensityKmPerKm2")
            w.indicator_source, w.indicator_date = e.get("source", ""), e.get("sourceDate", "")
            w.indicator_missingness = e.get("missingness", "")
            w.save()

    # ------------------------------------------------------------------ users
    def load_users(self, password):
        hashed = make_password(password)  # hash once; every demo account shares it
        persona_email = {name: f"demo.{role}@civicpulse.in" for role, name in PERSONAS.items()}
        rows = self.read("users.json")
        users = []
        for u in rows:
            role = u["role"]
            users.append(
                User(
                    email=persona_email.get(u["name"], u["email"]).lower(),
                    full_name=u["name"], role=role, phone=normalize_phone(u.get("phone", "")) or "", staff_code=u["id"],
                    department_id=u.get("department"), is_active=u.get("active", True),
                    last_login=dt(u.get("lastLogin")), password=hashed,
                    is_staff=role == "admin", is_superuser=role == "admin",
                )
            )
        users.append(
            User(
                email=persona_email[PERSONAS["citizen"]], full_name=PERSONAS["citizen"], role="citizen",
                phone=normalize_phone(CITIZEN_PHONE), staff_code="C001", password=hashed,
            )
        )
        User.objects.bulk_create(users)
        self.users = {u.full_name: u for u in User.objects.exclude(staff_code="")}
        # the demo citizen is registered like a real one (government-style sign-up: address, PIN code, ward)
        CitizenProfile.objects.create(user=self.users[PERSONAS["citizen"]], gender="female",
                                      address="12-5-48, Beach Road", locality="Siripuram", pincode="530003",
                                      ward_id=None)

        # officers' wards
        through = User.wards.through
        links = [
            through(user_id=self.users[u["name"]].id, ward_id=w) for u in rows for w in (u.get("wards") or [])
        ]
        through.objects.bulk_create(links)
        self.step("users", len(users))

    def known(self, label, rows, *keys):
        """Keep rows whose complaint references exist; report the rest instead of failing."""
        good = [r for r in rows if all(r.get(k) in self.ids for k in keys)]
        if len(good) < len(rows):
            self.skipped[label] = len(rows) - len(good)
        return good

    def user(self, name):
        return self.users.get(name) if name else None

    # ------------------------------------------------------------------ complaints
    def load_complaints(self):
        rows = self.read("complaints.json")
        self.complaint_rows = rows
        citizen = self.users[PERSONAS["citizen"]]

        group_codes = sorted({r["groupId"] for r in rows if r.get("groupId")})
        IssueGroup.objects.bulk_create([IssueGroup(code=g) for g in group_codes])
        groups = dict(IssueGroup.objects.values_list("code", "id"))

        objs = []
        for r in rows:
            ctx = r.get("context") or {}
            officer, assignee = self.user(r.get("officer")), self.user(r.get("assignedTo"))
            objs.append(
                Complaint(
                    code=r["id"], category_id=r["category"], department_id=r["department"],
                    description=r["description"], lat=r["lat"], lng=r["lng"], ward_id=r["ward"],
                    address=r.get("address", ""),
                    citizen=citizen if r["citizen"] == citizen.full_name else None,
                    citizen_name=r["citizen"], citizen_phone=r.get("phone", ""), source=r.get("source", "Web Portal"),
                    photo_url=r.get("photo") or "", photo_credit=r.get("photoCredit") or {},
                    status=r["status"], officer=officer, assigned_to=assignee,
                    created_at=dt(r["createdAt"]), due_at=dt(r["dueAt"]),
                    resolved_at=dt(r.get("resolvedAt")), closed_at=dt(r.get("closedAt")),
                    resolution_hours=r.get("resolutionHours"), is_overdue=r.get("overdue", False),
                    priority=r.get("priority", "Low"), priority_score=r.get("priorityScore") or 0,
                    priority_components=r.get("priorityComponents") or {}, is_safety=r.get("safety", False),
                    report_count=r.get("reportCount", 1), group_id=groups.get(r.get("groupId")),
                    rainfall_mm_day=ctx.get("rainfallMmDay"), rainfall_mm_3day=ctx.get("rainfallMm3Day"),
                    temp_max_c=ctx.get("tempMaxC"), ward_population=ctx.get("wardPopulation"),
                    ward_density=ctx.get("wardDensity"), is_synthetic=r.get("isSynthetic", True),
                )
            )
        Complaint.objects.bulk_create(objs, batch_size=500)
        self.ids = dict(Complaint.objects.values_list("code", "id"))
        self.step("complaints", len(objs))

        # links between complaints (need ids, so a second pass)
        updates = []
        for r in rows:
            dup, rec = r.get("duplicateOf"), r.get("recurrenceOf")
            if dup or rec:
                updates.append(
                    Complaint(
                        id=self.ids[r["id"]], duplicate_of_id=self.ids.get(dup), recurrence_of_id=self.ids.get(rec)
                    )
                )
        Complaint.objects.bulk_update(updates, ["duplicate_of", "recurrence_of"], batch_size=500)
        self.step("issue groups", len(group_codes))

        events = []
        for r in rows:
            cid = self.ids[r["id"]]
            for h in r.get("history", []):
                by = self.user(h.get("by"))
                events.append(
                    StatusEvent(
                        complaint_id=cid, status=h["status"], at=dt(h["at"]), by=by,
                        by_name=h.get("by", ""), note=(h.get("note") or "")[:255],
                    )
                )
        StatusEvent.objects.bulk_create(events, batch_size=1000)
        self.step("status events", len(events))

        evidence = self.known("evidence", self.read("evidence.json"), "complaintId")
        Evidence.objects.bulk_create(
            [
                Evidence(
                    code=e["id"], complaint_id=self.ids[e["complaintId"]],
                    staff=self.user(e.get("staff")), staff_name=e.get("staff", ""),
                    before_photo_url=e.get("beforePhoto") or "", after_photo_url=e.get("afterPhoto") or "",
                    before_credit=e.get("beforeCredit") or {}, after_credit=e.get("afterCredit") or {},
                    before_at=dt(e.get("beforeAt")), after_at=dt(e.get("afterAt")),
                    gps_lat=(e.get("gps") or [None, None])[0], gps_lng=(e.get("gps") or [None, None])[1],
                    distance_from_complaint_m=e.get("distanceFromComplaintM"),
                    location_ok=(e.get("checks") or {}).get("locationOk", False),
                    time_order_ok=(e.get("checks") or {}).get("timeOrderOk", False),
                    exif_present=(e.get("checks") or {}).get("exifPresent", False),
                    notes=e.get("notes", ""), status=e.get("status", "Pending Review"),
                    reviewer=self.user(e.get("reviewer")), reviewer_name=e.get("reviewer") or "",
                )
                for e in evidence
            ]
        )
        self.step("evidence", len(evidence))

    # ------------------------------------------------------------------ alerts, duplicates, recurrences, hotspots
    def load_intelligence(self):
        # Cluster alerts have no complaint (they point to a hotspot); the others must match a complaint.
        rows = self.read("alerts.json")
        cluster = [a for a in rows if not a.get("complaintId")]
        alerts = cluster + self.known("alerts", [a for a in rows if a.get("complaintId")], "complaintId")
        Alert.objects.bulk_create(
            [
                Alert(
                    code=a["id"], type=a["type"],
                    complaint_id=self.ids[a["complaintId"]] if a.get("complaintId") else None,
                    hotspot_code=a.get("hotspotId") or "", ward_id=a.get("ward"), category_id=a.get("category"),
                    created_at=dt(a["createdAt"]), reason=a.get("reason", "")[:255],
                    status=a.get("status", "New"), sla_hours=a.get("slaHours"),
                )
                for a in alerts
            ]
        )
        self.step("alerts", len(alerts))

        dups = self.known("duplicate pairs", self.read("duplicates.json"), "a", "b")
        DuplicateCandidate.objects.bulk_create(
            [
                DuplicateCandidate(
                    code=d["id"], complaint_a_id=self.ids[d["a"]], complaint_b_id=self.ids[d["b"]],
                    distance_m=d["distanceM"], time_gap_hours=d["timeGapHours"],
                    text_similarity=d["textSimilarity"], score=d["score"],
                    ground_truth=d.get("groundTruth") or "", status=d.get("status", "Pending"),
                )
                for d in dups
            ]
        )
        self.step("duplicate pairs", len(dups))

        recs = self.known("recurrences", self.read("recurrences.json"), "earlierId", "laterId")
        RecurrenceLink.objects.bulk_create(
            [
                RecurrenceLink(
                    code=r["id"], earlier_id=self.ids[r["earlierId"]], later_id=self.ids[r["laterId"]],
                    distance_m=r["distanceM"], gap_days=r["gapDays"], window=r.get("window", ""),
                    rationale=r.get("rationale", "")[:255], review_status=r.get("reviewStatus", "Pending"),
                )
                for r in recs
            ]
        )
        self.step("recurrences", len(recs))

        hs = self.read("hotspots.json")
        first = hs["hotspots"][0] if hs["hotspots"] else {}
        # The demo's hotspots are planted (known answers). They are shown until the first real DBSCAN run,
        # and they are the ground truth that run_hotspots is scored against.
        run = HotspotRun.objects.create(
            method="Planted (demo data)", eps_m=first.get("eps", 150), min_samples=first.get("minSamples", 5),
            metrics=hs.get("metrics", {}), grid_baseline=hs.get("gridBaseline", []), is_current=True,
            is_ground_truth=True,
        )
        tagged = {}
        for r in self.complaint_rows:  # each complaint carries its planted hotspot id
            if r.get("hotspotId"):
                tagged.setdefault(r["hotspotId"], []).append(r["id"])
        through = Hotspot.members.through
        members = []
        for h in hs["hotspots"]:
            spot = Hotspot.objects.create(
                run=run, code=h["id"], ward_id=h.get("ward"), center_lat=h["center"][0], center_lng=h["center"][1],
                radius_m=h["radiusM"], count=h["count"], open_count=h.get("openCount", 0),
                overdue_count=h.get("overdueCount", 0), dominant_category_id=h.get("dominantCategory"),
                category_mix=h.get("categoryMix", {}), earliest_due=dt(h.get("earliestDue")),
                avg_priority=h.get("avgPriority", 0), trend=h.get("trend", 0),
            )
            member_codes = [c for c in tagged.get(h["id"], h.get("memberIds", [])) if c in self.ids]
            members += [through(hotspot_id=spot.id, complaint_id=self.ids[c]) for c in member_codes]
        through.objects.bulk_create(members)
        self.step("hotspots", len(hs["hotspots"]))

    # ------------------------------------------------------------------ audit log and imports
    def load_admin_records(self):
        audit = self.read("audit.json")
        AuditLog.objects.bulk_create(
            [
                AuditLog(
                    code=a["id"], at=dt(a["at"]), actor=self.user(a.get("actor")), actor_name=a.get("actor", ""),
                    role=a.get("role", ""), action=a["action"], entity=a.get("entity", ""),
                    entity_id=a.get("entityId", ""), details=a.get("details", ""), ip=a.get("ip") or None,
                )
                for a in audit
            ]
        )
        self.step("audit entries", len(audit))

        imports = self.read("imports.json")
        ImportBatch.objects.bulk_create(
            [
                ImportBatch(
                    code=i["id"], file_name=i["file"], uploaded_by=self.user(i.get("uploadedBy")),
                    uploaded_by_name=i.get("uploadedBy", ""), at=dt(i["at"]), rows=i.get("rows", 0),
                    valid=i.get("valid", 0), issues=i.get("issues", {}), synthetic=i.get("synthetic", True),
                )
                for i in imports
            ]
        )
        self.step("import batches", len(imports))

    # ------------------------------------------------------------------ summary
    def report(self):
        rows = self.complaint_rows
        expected = {
            "complaints": len(rows),
            "open": sum(1 for r in rows if r.get("isOpen")),
            "overdue": sum(1 for r in rows if r.get("overdue")),
            "safety": sum(1 for r in rows if r.get("safety")),
        }
        actual = {
            "complaints": Complaint.objects.count(),
            "open": Complaint.objects.filter(status__in=Complaint.OPEN_STATUSES).count(),
            "overdue": Complaint.objects.filter(is_overdue=True).count(),
            "safety": Complaint.objects.filter(is_safety=True).count(),
        }
        self.stdout.write("\nCheck against the JSON files:")
        ok = True
        for key, want in expected.items():
            got = actual[key]
            mark = "OK " if got == want else "DIFF"
            ok &= got == want
            self.stdout.write(f"  [{mark}] {key:<12} json={want:<6} db={got}")
        by_status = Counter(Complaint.objects.values_list("status", flat=True))
        self.stdout.write("  by status: " + ", ".join(f"{k} {v}" for k, v in sorted(by_status.items())))
        if not ok:
            self.stdout.write(self.style.WARNING("Some counts differ – see DIFF rows above."))
        for label, n in self.skipped.items():
            msg = f"  skipped {n} {label} that point to complaints not in complaints.json"
            self.stdout.write(self.style.WARNING(msg))
        self.stdout.write("\nDemo logins (password as given with --password, default Demo@1234):")
        for role, name in PERSONAS.items():
            u = getattr(self, "users", {}).get(name)
            how = f"mobile {u.phone}" if role == "citizen" and u else \
                f"ID {u.staff_code} / mobile {u.phone or '-'}" if u else ""
            self.stdout.write(f"  {role:<13} demo.{role}@civicpulse.in  {how}")
        self.stdout.write(
            "  Citizens sign in with the mobile number and the SMS code; staff with mobile, ID or email,\n"
            "  the password, then the SMS code. Without an SMS gateway the code is shown on screen.")
