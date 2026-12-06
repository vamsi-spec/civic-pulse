from datetime import timedelta

import pytest
from django.utils import timezone

from apps.complaints.models import Complaint, StatusEvent
from apps.core import clock
from apps.core.models import Category, SystemConfig
from apps.intelligence import jobs
from apps.intelligence.models import Alert, DuplicateCandidate, Hotspot

pytestmark = pytest.mark.django_db


def add(code, category="pothole", ward=1, lat=17.75, lng=83.25, hours_ago=1, status="Open", text=None, **extra):
    cat = Category.objects.get(code=category)
    created = timezone.now() - timedelta(hours=hours_ago)
    c = Complaint.objects.create(
        code=code, category=cat, department=cat.department, description=text or f"{cat.name} reported at the corner",
        lat=lat, lng=lng, ward_id=ward, citizen_name="Someone", created_at=created,
        due_at=created + timedelta(hours=cat.sla_hours), status=status, is_safety=cat.is_safety, **extra)
    StatusEvent.objects.create(complaint=c, status="Submitted", at=created, by_name="Someone")
    return c


# ------------------------------------------------------------------ overdue and alerts
def test_overdue_scan_marks_and_alerts(world):
    late = add("CP-AP-00010", hours_ago=100)  # pothole SLA 72 h
    add("CP-AP-00011", hours_ago=10)
    add("CP-AP-00012", hours_ago=100, status="Closed")
    result = jobs.scan_overdue()
    late.refresh_from_db()
    assert late.is_overdue
    alert = Alert.objects.get(type="Overdue", complaint=late)
    assert "Overdue by" in alert.reason and "SLA 72h" in alert.reason
    assert result["alertsCreated"] == Alert.objects.filter(type="Overdue").count()
    assert not Alert.objects.filter(complaint__code__in=["CP-AP-00011", "CP-AP-00012"], type="Overdue").exists()
    assert jobs.scan_overdue()["alertsCreated"] == 0  # no duplicates on the next run

    late.status = "Resolved"
    late.save()
    assert jobs.scan_overdue()["alertsClosed"] >= 1
    alert.refresh_from_db()
    assert alert.status == "Resolved"


def test_alert_actions(world, login):
    late = add("CP-AP-00010", hours_ago=100)
    jobs.scan_overdue()
    code = Alert.objects.get(complaint=late).code
    officer = login(world["officer"])
    listed = officer.get("/api/alerts/?type=Overdue").json()
    assert listed[0]["complaintId"] == "CP-AP-00010" and listed[0]["overdueHours"] >= 28
    res = officer.post(f"/api/alerts/{code}/action/", {"status": "Escalated"})
    assert res.status_code == 200 and res.json()["status"] == "Escalated"
    late.refresh_from_db()
    assert late.is_escalated and late.priority == "High"
    assert officer.post(f"/api/alerts/{code}/action/", {"status": "Resolved"}).status_code == 200
    assert officer.post(f"/api/alerts/{code}/action/", {"status": "Acknowledged"}).status_code == 400
    assert login(world["field"]).post(f"/api/alerts/{code}/action/", {"status": "Resolved"}).status_code == 403


# ------------------------------------------------------------------ duplicates
def test_new_complaint_is_checked_for_duplicates_and_merged_on_confirm(world, login):
    citizen = login(world["citizen"])
    first = citizen.post("/api/complaints/", {"category": "pothole", "lat": 17.7500, "lng": 83.2500,
                                              "description": "Deep pothole in front of the temple gate"}).json()
    second = citizen.post("/api/complaints/", {"category": "pothole", "lat": 17.7501, "lng": 83.2501,
                                               "description": "Deep pothole near the temple gate"}).json()
    pair = DuplicateCandidate.objects.get()
    assert (pair.complaint_a.code, pair.complaint_b.code) == (first["id"], second["id"])
    assert pair.score >= 0.4 and pair.status == "Pending"

    officer = login(world["officer"])
    listed = officer.get("/api/duplicates/?status=Pending").json()
    assert listed[0]["id"] == pair.code and listed[0]["a"] == first["id"]
    res = officer.post(f"/api/duplicates/{pair.code}/review/", {"decision": "Confirmed"})
    assert res.status_code == 200 and res.json()["status"] == "Confirmed"
    a, b = Complaint.objects.get(code=first["id"]), Complaint.objects.get(code=second["id"])
    assert b.status == "Merged" and b.duplicate_of == a and a.group_id == b.group_id is not None
    assert a.report_count == 2 and a.priority_components["reports"] == 0.25
    assert officer.post(f"/api/duplicates/{pair.code}/review/", {"decision": "Rejected"}).status_code == 400


def test_far_or_different_reports_are_not_flagged(world, login):
    citizen = login(world["citizen"])
    citizen.post("/api/complaints/", {"category": "pothole", "lat": 17.7500, "lng": 83.2500,
                                      "description": "Deep pothole in front of the temple gate"})
    citizen.post("/api/complaints/", {"category": "pothole", "lat": 17.7600, "lng": 83.2500,  # ~1.1 km away
                                      "description": "Deep pothole in front of the temple gate"})
    assert not DuplicateCandidate.objects.exists()


def test_reject_keeps_reports_separate(world, login):
    a, b = add("CP-AP-00020"), add("CP-AP-00021")
    pair = DuplicateCandidate.objects.create(code="DP-001", complaint_a=a, complaint_b=b, distance_m=5,
                                             time_gap_hours=1, text_similarity=0.2, score=0.7)
    res = login(world["reviewer"]).post(f"/api/duplicates/{pair.code}/review/", {"decision": "Rejected"})
    assert res.status_code == 200
    b.refresh_from_db()
    assert b.status == "Open" and b.group_id is None


# ------------------------------------------------------------------ hotspots
def test_hotspot_run_and_endpoint(world, login):
    for i in range(7):
        add(f"CP-AP-001{i:02d}", category="pothole", lat=17.7700 + i * 0.0002, lng=83.2700, hours_ago=24 * i + 1)
    for i in range(5):
        add(f"CP-AP-002{i:02d}", category="pothole", lat=17.71 + i * 0.01, lng=83.21, hours_ago=5)
    run = jobs.run_hotspots(window_days=180, eps_m=150, min_samples=5)
    assert run.is_current and run.hotspots.count() == 1
    spot = run.hotspots.get()
    assert spot.count == 7 and spot.dominant_category_id == "pothole" and spot.code == "HS-01"

    data = login(world["officer"]).get("/api/hotspots/").json()
    assert data["run"]["method"] == "DBSCAN" and data["metrics"]["dbscan"]["clusters"] == 1
    h = data["hotspots"][0]
    for key in ["id", "ward", "wardName", "center", "radiusM", "count", "openCount", "overdueCount",
                "dominantCategory", "categoryMix", "earliestDue", "avgPriority", "trend", "memberIds"]:
        assert key in h
    assert len(h["memberIds"]) == 7


def test_new_run_replaces_current_and_scores_against_planted(world):
    from apps.intelligence.models import HotspotRun

    members = [add(f"CP-AP-003{i:02d}", lat=17.75 + i * 0.0002, lng=83.25) for i in range(6)]
    truth = HotspotRun.objects.create(method="Planted (demo data)", is_ground_truth=True, is_current=True)
    planted = Hotspot.objects.create(run=truth, code="HS-01", center_lat=17.75, center_lng=83.25, radius_m=100,
                                     count=6)
    planted.members.set(members)
    run = jobs.run_hotspots(window_days=30, eps_m=150, min_samples=5)
    truth.refresh_from_db()
    assert not truth.is_current and run.is_current
    assert run.metrics["dbscan"]["plantedRecovered"] == "1/1"


# ------------------------------------------------------------------ priority and config
def test_weight_change_reranks(world, login):
    c = Complaint.objects.get(code="CP-AP-00002")
    jobs.recompute_priorities()
    c.refresh_from_db()
    before = c.priority_score
    admin = login(world["admin"])
    weights = {"severity": 0.9, "overdue": 0.025, "recurrence": 0.025, "population": 0.025, "reports": 0.025}
    assert admin.put("/api/config/", {"weights": weights}, format="json").status_code == 200
    c.refresh_from_db()
    assert c.priority_score != before
    assert c.priority_score == pytest.approx(100 * sum(weights[k] * v for k, v in c.priority_components.items()),
                                             abs=0.1)


def test_run_job_endpoint_admin_only(world, login):
    assert login(world["officer"]).post("/api/intelligence/run/overdue/").status_code == 403
    res = login(world["admin"]).post("/api/intelligence/run/overdue/")
    assert res.status_code == 200 and "alertsCreated" in res.json()["result"]
    assert login(world["admin"]).post("/api/intelligence/run/nope/").status_code == 400


# ------------------------------------------------------------------ demo clock
def test_demo_clock_starts_at_reference_date(settings, db):
    settings.DEMO_CLOCK = True
    settings.DEMO_REFERENCE_DATE = "2026-11-07T12:30:00.000Z"
    SystemConfig.objects.create(key="dataset_meta", data={"seededAt": timezone.now().isoformat()})
    clock.reset_cache()
    assert abs((clock.now() - clock._parse("2026-11-07T12:30:00Z")).total_seconds()) < 5
    settings.DEMO_CLOCK = False
    assert abs((clock.now() - timezone.now()).total_seconds()) < 1
    clock.reset_cache()
