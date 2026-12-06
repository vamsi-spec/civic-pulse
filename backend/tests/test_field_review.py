import io
from datetime import timedelta

import pytest
from django.utils import timezone
from PIL import ExifTags, Image

from apps.complaints.models import Complaint, Evidence, StatusEvent
from apps.core.models import AuditLog, Category
from apps.intelligence.models import RecurrenceLink

pytestmark = pytest.mark.django_db
SITE = (17.75, 83.25)  # where the world fixture puts its complaints


def jpeg(taken=None, gps=None, name="photo.jpg"):
    """A phone-like JPEG, optionally with camera time and GPS metadata."""
    img, exif = Image.new("RGB", (1200, 900), (90, 120, 150)), Image.Exif()
    if taken:
        exif[306] = taken
        exif.get_ifd(ExifTags.IFD.Exif)[36867] = taken
    if gps:
        def dms(v):
            d = int(v)
            m = int((v - d) * 60)
            return (d, m, round(((v - d) * 60 - m) * 60, 2))

        exif.get_ifd(ExifTags.IFD.GPSInfo).update({1: "N", 2: dms(gps[0]), 3: "E", 4: dms(gps[1])})
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif.tobytes())
    buf.seek(0)
    buf.name = name
    return buf


@pytest.fixture
def job(world, login):
    """CP-AP-00001 (drainage) assigned to B. Suresh Kumar and started."""
    login(world["officer"]).post("/api/complaints/CP-AP-00001/assign/", {"staff": "B. Suresh Kumar"})
    login(world["field"]).post("/api/complaints/CP-AP-00001/status/", {"status": "In Progress"})
    return Complaint.objects.get(code="CP-AP-00001")


def upload(client, before, after, **extra):
    return client.post("/api/evidence/", {"complaint": "CP-AP-00001", "before_photo": before, "after_photo": after,
                                          **extra}, format="multipart")


# ------------------------------------------------------------------ upload
def test_upload_with_camera_metadata_passes_all_checks(world, login, job):
    res = upload(login(world["field"]), jpeg("2026:11:20 10:00:00", (17.7501, 83.2501), "b.jpg"),
                 jpeg("2026:11:20 11:30:00", (17.7501, 83.2501), "a.jpg"), notes="Lid replaced")
    assert res.status_code == 201, res.content
    ev = res.json()
    assert ev["checks"] == {"locationOk": True, "timeOrderOk": True, "exifPresent": True}
    assert ev["distanceFromComplaintM"] < 30 and ev["status"] == "Pending Review"
    assert ev["afterPhoto"].startswith("http") and "/media/evidence/" in ev["afterPhoto"]
    job.refresh_from_db()
    assert job.status == "Resolved" and job.resolved_at
    stored = Evidence.objects.get(code=ev["id"])
    with Image.open(stored.after_photo.path) as img:
        assert not img.getexif()  # location metadata removed from the stored copy
    assert AuditLog.objects.filter(action="Evidence uploaded", entity_id="CP-AP-00001").exists()


def test_upload_without_metadata_uses_browser_values(world, login, job):
    now = timezone.now()
    res = upload(login(world["field"]), jpeg(name="b.jpg"), jpeg(name="a.jpg"),
                 before_at=(now - timedelta(hours=1)).isoformat(), after_at=now.isoformat(),
                 gps_lat=17.7600, gps_lng=83.2500)  # ~1.1 km away
    assert res.status_code == 201
    checks = res.json()["checks"]
    assert checks == {"locationOk": False, "timeOrderOk": True, "exifPresent": False}


def test_after_photo_before_before_photo_fails_time_check(world, login, job):
    res = upload(login(world["field"]), jpeg("2026:11:20 12:00:00", SITE, "b.jpg"),
                 jpeg("2026:11:20 09:00:00", SITE, "a.jpg"))
    assert res.json()["checks"]["timeOrderOk"] is False


def test_upload_rules(world, login, job):
    other = login(world["roads_field"])
    assert upload(other, jpeg(name="b.jpg"), jpeg(name="a.jpg")).status_code == 403  # not their job
    assert login(world["officer"]).post("/api/evidence/", {}).status_code == 403  # field staff only
    bad = io.BytesIO(b"not an image")
    bad.name = "x.jpg"
    assert upload(login(world["field"]), bad, jpeg(name="a.jpg")).status_code == 400
    Complaint.objects.filter(pk=job.pk).update(status="Assigned")
    res = upload(login(world["field"]), jpeg(name="b.jpg"), jpeg(name="a.jpg"))
    assert res.status_code == 400 and "Start the work" in res.json()["detail"]


# ------------------------------------------------------------------ reviewer decisions
def uploaded(world, login):
    res = upload(login(world["field"]), jpeg("2026:11:20 10:00:00", SITE, "b.jpg"),
                 jpeg("2026:11:20 11:00:00", SITE, "a.jpg"))
    return res.json()["id"]


def test_approve_closes_the_complaint(world, login, job):
    code = uploaded(world, login)
    reviewer = login(world["reviewer"])  # drainage, same as the job
    assert code in [e["id"] for e in reviewer.get("/api/evidence/", {"status": "Pending Review"}).json()]
    res = reviewer.post(f"/api/evidence/{code}/decision/", {"decision": "Approved", "comment": "Looks good"})
    assert res.status_code == 200 and res.json()["status"] == "Approved" and res.json()["reviewer"] == "M. Anitha Devi"
    job.refresh_from_db()
    assert job.status == "Closed" and job.closed_at
    timeline = list(StatusEvent.objects.filter(complaint=job).order_by("at").values_list("status", flat=True))
    assert timeline[-3:] == ["In Progress", "Resolved", "Closed"]
    assert reviewer.post(f"/api/evidence/{code}/decision/", {"decision": "Reopened"}).status_code == 400


def test_reopen_and_more_evidence(world, login, job):
    code = uploaded(world, login)
    login(world["reviewer"]).post(f"/api/evidence/{code}/decision/", {"decision": "Reopened"})
    job.refresh_from_db()
    assert job.status == "Reopened"
    # field worker redoes the repair: Reopened → In Progress → Resolved in one upload
    second = uploaded(world, login)
    job.refresh_from_db()
    assert job.status == "Resolved"
    login(world["reviewer"]).post(f"/api/evidence/{second}/decision/", {"decision": "More Evidence Requested"})
    job.refresh_from_db()
    assert job.status == "In Progress"


def test_reviewer_limited_to_own_department(world, login, job, make_user, reference):
    code = uploaded(world, login)
    roads_reviewer = make_user("reviewer", department=reference["roads"])
    client = login(roads_reviewer)
    assert client.get("/api/evidence/").json() == []  # queue shows only roads evidence
    res = client.post(f"/api/evidence/{code}/decision/", {"decision": "Approved"})
    assert res.status_code == 403 and "drainage" in res.json()["detail"]
    # the same rule applies to plain status changes
    assert client.post("/api/complaints/CP-AP-00001/status/", {"status": "Closed"}).status_code == 403


def test_field_staff_see_only_their_uploads(world, login, job):
    uploaded(world, login)
    assert len(login(world["field"]).get("/api/evidence/").json()) == 1
    assert login(world["roads_field"]).get("/api/evidence/").json() == []


# ------------------------------------------------------------------ repeat complaints
def closed_complaint(code, days_ago, lat=17.7700, lng=83.2700, category="garbage"):
    cat = Category.objects.get(code=category) if Category.objects.filter(code=category).exists() else None
    cat = cat or Category.objects.create(code=category, name=category.title(), department_id="roads", severity=0.5,
                                         sla_hours=24)
    t = timezone.now() - timedelta(days=days_ago + 2)
    return Complaint.objects.create(
        code=code, category=cat, department=cat.department, description="Garbage pile near the market", lat=lat,
        lng=lng, ward_id=1, citizen_name="Someone", created_at=t, due_at=t + timedelta(hours=24), status="Closed",
        resolved_at=t + timedelta(days=1), closed_at=t + timedelta(days=2))


def test_new_report_after_closure_creates_repeat_link(world, login):
    earlier = closed_complaint("CP-AP-00050", days_ago=12)
    res = login(world["citizen"]).post("/api/complaints/", {
        "category": "garbage", "description": "Garbage dumped again near the market", "lat": 17.7702, "lng": 83.2700})
    assert res.status_code == 201
    link = RecurrenceLink.objects.get()
    assert link.earlier == earlier and link.later.code == res.json()["id"] and link.window == "30 days"
    later = Complaint.objects.get(code=res.json()["id"])
    assert later.recurrence_of == earlier and later.priority_components["recurrence"] == 1

    officer = login(world["officer"])
    rows = officer.get("/api/recurrences/").json()
    assert rows[0]["earlierId"] == "CP-AP-00050" and rows[0]["reviewStatus"] == "Pending"
    res = officer.post(f"/api/recurrences/{link.code}/review/", {"decision": "Not related"})
    assert res.status_code == 200 and res.json()["reviewStatus"] == "Not related"
    later.refresh_from_db()
    assert later.recurrence_of is None and later.priority_components["recurrence"] == 0
    assert officer.post(f"/api/recurrences/{link.code}/review/", {"decision": "Confirmed"}).status_code == 400


def test_no_link_when_far_or_too_long_ago(world, login):
    closed_complaint("CP-AP-00051", days_ago=200)
    closed_complaint("CP-AP-00052", days_ago=5, lat=17.7800)  # ~1.1 km
    login(world["citizen"]).post("/api/complaints/", {
        "category": "garbage", "description": "Garbage dumped again near the market", "lat": 17.7702, "lng": 83.2700})
    assert not RecurrenceLink.objects.exists()
