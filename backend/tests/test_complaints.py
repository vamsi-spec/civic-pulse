import io
from datetime import timedelta

import pytest
from PIL import Image

from apps.complaints.models import Complaint
from apps.core.models import AuditLog
from apps.intelligence.models import Alert
from tests.conftest import png_bytes

pytestmark = pytest.mark.django_db
INSIDE_W1 = {"lat": 17.75, "lng": 83.25}
INSIDE_W2 = {"lat": 17.75, "lng": 83.35}


# ------------------------------------------------------------------ list and detail
def test_list_filters(world, login):
    api = login(world["officer"])
    data = api.get("/api/complaints/?page_size=100").json()
    assert data["count"] == 3
    assert "history" not in data["results"][0]  # light list by default
    assert api.get("/api/complaints/?status=open").json()["count"] == 2
    assert api.get("/api/complaints/?status=Closed").json()["count"] == 1
    assert api.get("/api/complaints/?ward=2").json()["count"] == 1
    assert api.get("/api/complaints/?category=open_manhole&safety=true").json()["count"] == 1
    assert api.get("/api/complaints/?search=00002").json()["count"] == 1
    ids = [c["id"] for c in api.get("/api/complaints/?ordering=code").json()["results"]]
    assert ids == ["CP-AP-00001", "CP-AP-00002", "CP-AP-00003"]
    assert "history" in api.get("/api/complaints/?include=history").json()["results"][0]


def test_citizen_lists_only_own(world, login):
    data = login(world["citizen"]).get("/api/complaints/").json()
    assert {c["id"] for c in data["results"]} == {"CP-AP-00001", "CP-AP-00003"}


def test_detail_shape_and_privacy(world, login, api):
    officer_view = login(world["officer"]).get("/api/complaints/cp-ap-00002/").json()  # lookup ignores case
    assert officer_view["citizen"] == "Ravi Kumar" and officer_view["phone"].endswith("12345")
    assert officer_view["history"][0]["status"] == "Submitted"
    for key in ["id", "wardName", "dueAt", "isOpen", "priorityComponents", "context", "hotspotId", "history"]:
        assert key in officer_view

    tracked = login(world["citizen"]).get("/api/complaints/CP-AP-00002/").json()  # someone else's complaint
    assert tracked["citizen"] == "Citizen (name hidden)"
    assert "12345" not in tracked["phone"]
    assert tracked["history"][0]["by"] == "Citizen"
    assert login(world["officer"]).get("/api/complaints/CP-AP-99999/").status_code == 404


def test_mine(world, login):
    mine = login(world["citizen"]).get("/api/complaints/mine/").json()
    assert {c["id"] for c in mine} == {"CP-AP-00001", "CP-AP-00003"}
    assert "history" in mine[0]


# ------------------------------------------------------------------ create
def test_citizen_submits_with_photo(world, login):
    api = login(world["citizen"])
    res = api.post("/api/complaints/", {"category": "open_manhole", "description": "Manhole lid missing near school",
                                        "photo": png_bytes(), **INSIDE_W2}, format="multipart")
    assert res.status_code == 201, res.content
    c = res.json()
    assert c["id"] == "CP-AP-00004"
    assert c["ward"] == 2 and c["wardName"] == "Kommadi"
    assert c["status"] == "Open" and c["citizen"] == "Lakshmi Prasanna"
    assert c["priority"] == "High" and c["safety"] is True
    assert c["history"][0]["status"] == "Submitted"
    obj = Complaint.objects.get(code="CP-AP-00004")
    assert abs((obj.due_at - obj.created_at) - timedelta(hours=6)) < timedelta(seconds=1)
    assert obj.officer == world["officer"]  # routed to the ward officer
    with Image.open(obj.photo.path) as img:
        assert img.format == "JPEG" and max(img.size) == 1600
    assert Alert.objects.filter(complaint=obj, type="Safety").exists()
    assert AuditLog.objects.filter(action="Complaint submitted", entity_id="CP-AP-00004").exists()


def test_safety_keyword_raises_alert_for_other_category(world, login):
    res = login(world["citizen"]).post("/api/complaints/", {
        "category": "pothole", "description": "Big pothole and a live wire hanging on the road", **INSIDE_W1,
    }, format="json")
    assert res.status_code == 201
    alert = Alert.objects.get(complaint__code=res.json()["id"])
    assert "exposed wire" in alert.reason


def test_create_rejects_bad_input(world, login):
    api = login(world["citizen"])
    outside = api.post("/api/complaints/", {"category": "pothole", "description": "Pothole on the main road",
                                            "lat": 18.5, "lng": 83.25}, format="json")
    assert outside.status_code == 400 and "outside" in outside.json()["detail"]
    short = api.post("/api/complaints/", {"category": "pothole", "description": "short", **INSIDE_W1}, format="json")
    assert short.status_code == 400
    fake = io.BytesIO(b"not an image")
    fake.name = "x.jpg"
    bad = api.post("/api/complaints/", {"category": "pothole", "description": "Pothole on the main road",
                                        "photo": fake, **INSIDE_W1}, format="multipart")
    assert bad.status_code == 400 and "photo" in bad.json()


def test_field_staff_cannot_submit(world, login):
    res = login(world["field"]).post("/api/complaints/", {"category": "pothole",
                                                          "description": "Pothole on the main road", **INSIDE_W1})
    assert res.status_code == 403


# ------------------------------------------------------------------ workflow
def test_full_workflow(world, login):
    code = "CP-AP-00001"
    officer = login(world["officer"])
    assert officer.post(f"/api/complaints/{code}/status/", {"status": "Closed"}).status_code == 400  # Open → Closed

    res = officer.post(f"/api/complaints/{code}/assign/", {"staff": "B. Suresh Kumar"})
    assert res.status_code == 200 and res.json()["assignedTo"] == "B. Suresh Kumar"
    assert res.json()["status"] == "Assigned"

    field = login(world["field"])
    assert field.post(f"/api/complaints/{code}/status/", {"status": "In Progress"}).status_code == 200
    res = field.post(f"/api/complaints/{code}/status/", {"status": "Resolved", "note": "Lid replaced"})
    assert res.status_code == 200 and res.json()["resolvedAt"]
    assert field.post(f"/api/complaints/{code}/status/", {"status": "Closed"}).status_code == 403  # not field's call

    res = login(world["reviewer"]).post(f"/api/complaints/{code}/status/", {"status": "Closed"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "Closed" and body["isOpen"] is False and body["closedAt"]
    assert [h["status"] for h in body["history"]] == ["Submitted", "Assigned", "In Progress", "Resolved", "Closed"]
    actions = list(AuditLog.objects.filter(entity_id=code).values_list("action", flat=True))
    assert actions.count("Status changed") == 3 and "Complaint assigned" in actions


def test_assignment_rules(world, login):
    officer = login(world["officer"])
    wrong_dept = officer.post("/api/complaints/CP-AP-00001/assign/", {"staff": "D. Rajesh"})
    assert wrong_dept.status_code == 400 and "drainage" in wrong_dept.json()["detail"]
    assert officer.post("/api/complaints/CP-AP-00001/assign/", {"staff": "Nobody"}).status_code == 400
    assert officer.post("/api/complaints/CP-AP-00003/assign/", {"staff": "D. Rajesh"}).status_code == 400  # closed
    assert login(world["citizen"]).post("/api/complaints/CP-AP-00001/assign/",
                                        {"staff": "B. Suresh Kumar"}).status_code == 403


def test_field_staff_only_change_own_jobs(world, login):
    login(world["officer"]).post("/api/complaints/CP-AP-00002/assign/", {"staff": "D. Rajesh"})
    res = login(world["field"]).post("/api/complaints/CP-AP-00002/status/", {"status": "In Progress"})
    assert res.status_code == 403


def test_escalate(world, login):
    res = login(world["commissioner"]).post("/api/complaints/CP-AP-00002/escalate/", {"reason": "Busy junction"})
    assert res.status_code == 200
    body = res.json()
    assert body["priority"] == "High" and body["escalated"] is True
    assert body["history"][-1] == {**body["history"][-1], "status": "Escalated", "note": "Busy junction (level 3)"}


def test_related(world, login):
    c1, c3 = Complaint.objects.get(code="CP-AP-00001"), Complaint.objects.get(code="CP-AP-00003")
    c1.recurrence_of = c3
    c1.save()
    data = login(world["officer"]).get("/api/complaints/CP-AP-00003/related/").json()
    assert [c["id"] for c in data["recurrence"]] == ["CP-AP-00001"] and data["group"] == []


# ------------------------------------------------------------------ audit and users
def test_audit_log_admin_only(world, login):
    login(world["officer"]).post("/api/complaints/CP-AP-00001/assign/", {"staff": "B. Suresh Kumar"})
    assert login(world["officer"]).get("/api/audit/").status_code == 403
    data = login(world["admin"]).get("/api/audit/?page_size=50").json()
    assert data["count"] >= 1
    row = next(r for r in data["results"] if r["action"] == "Complaint assigned")
    assert set(row) == {"id", "at", "actor", "role", "action", "entity", "entityId", "details", "ip"}
    assert row["actor"] == "K. Ravi Teja"


def test_staff_list(world, login):
    users = login(world["officer"]).get("/api/users/?role=field").json()
    assert {u["name"] for u in users} == {"B. Suresh Kumar", "D. Rajesh"}
    assert set(users[0]) == {"id", "name", "role", "email", "phone", "active", "lastLogin", "wards", "department"}
    assert login(world["citizen"]).get("/api/users/").status_code == 403
