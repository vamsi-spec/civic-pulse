"""
Production workflow (phase P3): working-day deadlines, On Hold, transfer, automatic escalation, citizen rating and
reopen, notes, notifications, merge notices, settings checks and SLA reports. Ends with the scripted end-to-end
run as six users: submit → transfer → breach → escalation → fix → "not fixed" reopen → fix → close.
"""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.utils import timezone

from apps.complaints.models import Complaint
from apps.complaints.workflow import escalate_overdue
from apps.core.models import AuditLog, SystemConfig
from apps.notifications.models import Notification

ALL_DAYS = {"workdays": [0, 1, 2, 3, 4, 5, 6], "holidays": []}


def kinds(user):
    return set(Notification.objects.filter(user=user).values_list("kind", flat=True))


def set_config(**data):
    cfg = SystemConfig.objects.get(key="default")
    cfg.data = {**cfg.data, **data}
    cfg.save()


@pytest.fixture
def every_day(world):
    set_config(slaCalendar=ALL_DAYS)  # no Sundays or holidays: timing assertions stay exact on any test date
    return world


# ------------------------------------------------------------------ On Hold
def test_hold_needs_a_reason_and_pauses_the_deadline(every_day, login):
    w = every_day
    officer, field = login(w["officer"]), login(w["roads_field"])
    officer.post("/api/complaints/CP-AP-00002/assign/", {"staff": "D. Rajesh"}, format="json")
    assert field.post("/api/complaints/CP-AP-00002/status/", {"status": "On Hold"}).status_code == 400
    res = field.post("/api/complaints/CP-AP-00002/status/", {"status": "On Hold", "note": "Need the house number"})
    assert res.status_code == 200 and res.json()["status"] == "On Hold" and res.json()["onHoldSince"]
    assert "status" in kinds(w["other_citizen"])  # the citizen is told what is needed

    c = Complaint.objects.get(code="CP-AP-00002")
    due_before = c.due_at
    Complaint.objects.filter(pk=c.pk).update(on_hold_since=timezone.now() - timedelta(hours=10))
    res = field.post("/api/complaints/CP-AP-00002/status/", {"status": "In Progress"})
    assert res.status_code == 200
    c.refresh_from_db()
    assert c.on_hold_since is None and c.paused_hours == pytest.approx(10, abs=0.05)
    assert abs((c.due_at - due_before) - timedelta(hours=10)) < timedelta(minutes=1)
    assert "deadline moved" in c.history.order_by("-at").first().note


def test_overdue_scan_and_escalation_skip_on_hold(every_day, login):
    from apps.intelligence.jobs import scan_overdue

    past = timezone.now() - timedelta(hours=1)
    Complaint.objects.filter(code="CP-AP-00002").update(status="On Hold", due_at=past, on_hold_since=past)
    scan_overdue()
    escalate_overdue(now=timezone.now() + timedelta(days=10))
    c = Complaint.objects.get(code="CP-AP-00002")
    assert not c.is_overdue and c.escalation_level == 0


# ------------------------------------------------------------------ transfer
def test_transfer_rules(world, login):
    assert login(world["field"]).post("/api/complaints/CP-AP-00002/transfer/",
                                      {"category": "open_manhole", "reason": "wrong type"}).status_code == 403
    officer = login(world["officer"])
    assert officer.post("/api/complaints/CP-AP-00002/transfer/", {"category": "open_manhole"}).status_code == 400
    assert officer.post("/api/complaints/CP-AP-00002/transfer/",
                        {"category": "nope", "reason": "wrong type"}).status_code == 400
    assert officer.post("/api/complaints/CP-AP-00003/transfer/",  # closed
                        {"category": "open_manhole", "reason": "wrong type"}).status_code == 400

    officer.post("/api/complaints/CP-AP-00002/assign/", {"staff": "D. Rajesh"}, format="json")
    res = officer.post("/api/complaints/CP-AP-00002/transfer/",
                       {"category": "open_manhole", "reason": "It is a manhole, not a pothole"})
    body = res.json()
    assert res.status_code == 200
    assert (body["category"], body["department"], body["status"], body["assignedTo"]) == (
        "open_manhole", "drainage", "Open", None)
    assert body["safety"] is True and body["history"][-1]["status"] == "Transferred"
    assert "transfer" in kinds(world["roads_field"]) and "transfer" in kinds(world["reviewer"])
    assert AuditLog.objects.filter(action="Complaint transferred", entity_id="CP-AP-00002").exists()


# ------------------------------------------------------------------ citizen rating and reopen
def test_rating_and_reopen_rules(world, login):
    c = Complaint.objects.get(code="CP-AP-00003")  # closed, reported by world["citizen"]
    Complaint.objects.filter(pk=c.pk).update(closed_at=timezone.now() - timedelta(days=1))
    other = login(world["other_citizen"])
    assert other.post("/api/complaints/CP-AP-00003/feedback/", {"rating": 4}).status_code == 403
    me = login(world["citizen"])
    assert me.post("/api/complaints/CP-AP-00003/feedback/", {"rating": 9}).status_code == 400
    assert me.post("/api/complaints/CP-AP-00002/feedback/", {"rating": 4}).status_code == 403  # not mine
    assert me.post("/api/complaints/CP-AP-00001/feedback/", {"rating": 4}).status_code == 400  # still open

    res = me.post("/api/complaints/CP-AP-00003/feedback/", {"rating": 1, "feedback": "Still a hole"})
    assert res.status_code == 200 and res.json()["rating"] == 1
    assert "rating" in kinds(world["officer"])  # low ratings reach the ward officer

    assert me.post("/api/complaints/CP-AP-00003/reopen-request/", {"reason": "no"}).status_code == 400
    Complaint.objects.filter(pk=c.pk).update(closed_at=timezone.now() - timedelta(days=8))
    late = me.post("/api/complaints/CP-AP-00003/reopen-request/", {"reason": "The hole is back"})
    assert late.status_code == 400 and "7 days" in late.json()["detail"]

    Complaint.objects.filter(pk=c.pk).update(closed_at=timezone.now() - timedelta(days=2))
    res = me.post("/api/complaints/CP-AP-00003/reopen-request/", {"reason": "The hole is back"})
    body = res.json()
    assert res.status_code == 200 and body["status"] == "Reopened" and body["reopenCount"] == 1
    assert "reopen" in kinds(world["officer"])


# ------------------------------------------------------------------ notes
def test_internal_notes_are_hidden_from_the_citizen(world, login):
    officer, citizen = login(world["officer"]), login(world["citizen"])
    officer.post("/api/complaints/CP-AP-00001/notes/", {"text": "Check the drain map first", "internal": True},
                 format="json")
    res = officer.post("/api/complaints/CP-AP-00001/notes/", {"text": "Team arrives by 4 pm", "internal": False},
                       format="json")
    assert res.status_code == 201 and len(res.json()["notes"]) == 2
    seen = citizen.get("/api/complaints/CP-AP-00001/notes/").json()["notes"]
    assert [n["text"] for n in seen] == ["Team arrives by 4 pm"] and seen[0]["author"] == "Ward officer"
    assert "note" in kinds(world["citizen"])

    res = citizen.post("/api/complaints/CP-AP-00001/notes/", {"text": "Thank you", "internal": True}, format="json")
    assert res.status_code == 201 and res.json()["notes"][-1]["internal"] is False  # citizens cannot hide notes
    assert "note" in kinds(world["officer"])
    assert login(world["other_citizen"]).get("/api/complaints/CP-AP-00001/notes/").status_code == 403


# ------------------------------------------------------------------ notifications API
def test_notifications_api(world, login):
    from apps.notifications.services import notify

    notify([world["officer"], world["officer"], None], "status", "One", "body")
    notify([world["officer"]], "status", "Two")
    client = login(world["officer"])
    body = client.get("/api/notifications/").json()
    assert body["unread"] == 2 and [n["title"] for n in body["items"]] == ["Two", "One"]
    first = body["items"][0]["id"]
    assert client.post("/api/notifications/read/", {"ids": [first]}, format="json").json()["unread"] == 1
    assert client.post("/api/notifications/read/", {"all": True}, format="json").json()["unread"] == 0
    assert login(world["citizen"]).get("/api/notifications/").json()["unread"] == 0  # only your own


def test_merge_tells_every_reporter(world):
    from apps.intelligence.jobs import merge

    a, b = Complaint.objects.get(code="CP-AP-00001"), Complaint.objects.get(code="CP-AP-00002")
    merge(SimpleNamespace(user=world["officer"]), a, b, timezone.now())
    assert "merged" in kinds(world["citizen"]) and "merged" in kinds(world["other_citizen"])


# ------------------------------------------------------------------ settings
def test_workflow_settings_are_checked(world, login):
    admin = login(world["admin"])
    bad = [{"escalation": {"level2AfterHours": 48, "level3AfterHours": 24}},
           {"slaCalendar": {"workdays": [], "holidays": []}},
           {"slaCalendar": {"workdays": [0, 1], "holidays": ["31/12/2026"]}}]
    for body in bad:
        assert admin.put("/api/config/", body, format="json").status_code == 400
    good = {"slaCalendar": {"workdays": [0, 1, 2, 3, 4, 5], "holidays": ["2026-12-25"]},
            "escalation": {"enabled": True, "level2AfterHours": 12, "level3AfterHours": 48}}
    assert admin.put("/api/config/", good, format="json").status_code == 200
    assert SystemConfig.current()["escalation"]["level2AfterHours"] == 12


def test_escalation_can_be_turned_off(world):
    set_config(escalation={"enabled": False})
    assert "skipped" in escalate_overdue(now=timezone.now() + timedelta(days=30))


# ------------------------------------------------------------------ reports
def test_report_access_and_department_scope(world, login):
    today = timezone.localdate()
    q = f"from={today - timedelta(days=7)}&to={today}"
    assert login(world["citizen"]).get(f"/api/reports/sla/?{q}").status_code == 403
    assert login(world["field"]).get(f"/api/reports/sla/?{q}").status_code == 403
    body = login(world["commissioner"]).get(f"/api/reports/sla/?{q}").json()
    assert body["overall"]["total"] == 3
    reviewer = login(world["reviewer"]).get(f"/api/reports/sla/?{q}&department=roads").json()
    assert {d["id"] for d in reviewer["byDepartment"]} == {"drainage"}  # reviewers see their own department
    assert login(world["admin"]).get("/api/reports/sla/?from=2026-13-01").status_code == 400


def test_monthly_report_job(world, mailoutbox, settings):
    from apps.analytics.reports import monthly_report

    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    filed = timezone.localtime(Complaint.objects.get(code="CP-AP-00001").created_at).date()
    first_of_next = (filed.replace(day=1) + timedelta(days=32)).replace(day=1)  # the 1st after the test data's month
    result = monthly_report(now=timezone.make_aware(timezone.datetime(first_of_next.year, first_of_next.month, 1, 6)))
    assert result["complaints"] == 3 and result["emailed"] == 1
    assert mailoutbox[0].attachments[0][0].endswith(".pdf")
    assert "report" in kinds(world["commissioner"])


# ------------------------------------------------------------------ the scripted end-to-end run (six users)
def test_end_to_end_six_users(every_day, login):
    w = every_day
    citizen, officer, field = login(w["citizen"]), login(w["officer"]), login(w["field"])
    reviewer, commissioner, admin = login(w["reviewer"]), login(w["commissioner"]), login(w["admin"])

    # 1. citizen submits a "pothole" that is really an open manhole
    res = citizen.post("/api/complaints/", {"category": "pothole", "lat": 17.76, "lng": 83.24,
                                            "description": "Big hole near the bus stop, cover missing"}, format="json")
    assert res.status_code == 201, res.content
    code = res.json()["id"]
    assert "new" in kinds(w["officer"])

    # 2. officer transfers it to Drainage → safety deadline (6 h, round the clock), then assigns the drainage worker
    res = officer.post(f"/api/complaints/{code}/transfer/", {"category": "open_manhole",
                                                             "reason": "Missing manhole cover, not a pothole"})
    assert res.json()["department"] == "drainage"
    c = Complaint.objects.get(code=code)
    assert abs((c.due_at - c.created_at) - timedelta(hours=6)) < timedelta(seconds=1)
    assert officer.post(f"/api/complaints/{code}/assign/", {"staff": "B. Suresh Kumar"},
                        format="json").json()["status"] == "Assigned"

    # 3. the deadline passes: the worker escalates step by step and tells each level
    assert escalate_overdue(now=c.due_at + timedelta(hours=2))["level1"] >= 1
    assert "escalation" in kinds(w["officer"])
    escalate_overdue(now=c.due_at + timedelta(hours=30))
    assert Complaint.objects.get(code=code).escalation_level == 2
    assert "escalation" in kinds(w["reviewer"])  # drainage has no head account, so its reviewers are told
    assert "escalation" in kinds(w["citizen"])
    escalate_overdue(now=c.due_at + timedelta(hours=80))
    c.refresh_from_db()
    assert c.escalation_level == 3 and c.is_escalated and c.priority == "High"
    assert "escalation" in kinds(w["commissioner"])
    assert AuditLog.objects.filter(entity_id=code, action="Complaint escalated",
                                   actor_name="CivicPulse (automatic)").count() == 3
    escalate_overdue(now=c.due_at + timedelta(hours=90))  # already at the top: nothing more for this one
    assert AuditLog.objects.filter(entity_id=code, action="Complaint escalated").count() == 3

    # 4. field worker fixes it, reviewer closes it
    assert field.post(f"/api/complaints/{code}/status/", {"status": "In Progress"}).status_code == 200
    assert field.post(f"/api/complaints/{code}/status/", {"status": "Resolved"}).status_code == 200
    assert reviewer.post(f"/api/complaints/{code}/status/", {"status": "Closed"}).json()["status"] == "Closed"
    assert "status" in kinds(w["citizen"])

    # 5. citizen: not fixed → reopened with a fresh deadline and ladder; the worker is told
    res = citizen.post(f"/api/complaints/{code}/reopen-request/", {"reason": "Cover is loose and rocking"})
    body = res.json()
    assert body["status"] == "Reopened" and body["escalationLevel"] == 0 and body["reopenCount"] == 1
    assert "reopen" in kinds(w["field"])

    # 6. fixed again and closed; the citizen rates it
    field.post(f"/api/complaints/{code}/status/", {"status": "In Progress"})
    field.post(f"/api/complaints/{code}/status/", {"status": "Resolved"})
    reviewer.post(f"/api/complaints/{code}/status/", {"status": "Closed"})
    body = citizen.post(f"/api/complaints/{code}/feedback/", {"rating": 5, "feedback": "Fixed properly"}).json()
    assert body["status"] == "Closed" and body["rating"] == 5

    history = [h["status"] for h in commissioner.get(f"/api/complaints/{code}/").json()["history"]]
    for step in ["Submitted", "Transferred", "Assigned", "Escalated", "Resolved", "Closed", "Reopened", "Rated"]:
        assert step in history, step

    # the commissioner's report and the admin's downloads include it
    today = timezone.localdate()
    q = f"from={today - timedelta(days=1)}&to={today + timedelta(days=1)}"
    report = commissioner.get(f"/api/reports/sla/?{q}").json()["overall"]
    assert report["level3"] >= 1 and report["reopened"] >= 1 and report["avgRating"] == 5
    pdf = admin.get(f"/api/reports/sla/?{q}&download=pdf")
    xlsx = admin.get(f"/api/reports/sla/?{q}&download=xlsx")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
