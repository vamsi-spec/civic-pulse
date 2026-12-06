"""
Personal data duties (DPDP Act 2023 / DPDP Rules 2025, production phase P7): notice and consent, download my
data, delete my account, privacy requests with a 90-day deadline, and the nightly retention job.
"""

import json
from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone

from apps.accounts.models import User
from apps.complaints.models import Complaint, ComplaintNote, StatusEvent
from apps.core.models import AuditLog
from apps.notifications.models import Message, Notification
from apps.notifications.services import notify
from apps.privacy.models import PrivacyRequest
from apps.privacy.services import ANON, retention_job

VERSION = settings.PRIVACY_NOTICE_VERSION


def test_privacy_facts_are_public(api):
    body = api.get("/api/public/privacy/").json()
    assert body["version"] == VERSION and body["responseDays"] == 90
    assert body["retention"]["personalDetailsDaysAfterClosure"] == settings.PRIVACY_RETENTION_DAYS
    assert set(body["grievanceOfficer"]) >= {"name", "email", "address"}


def test_citizens_must_accept_the_notice_when_required(world, login, settings):
    settings.PRIVACY_CONSENT_REQUIRED = True
    citizen = login(world["citizen"])
    me = citizen.get("/api/auth/me/").json()
    assert me["privacyRequired"] is True
    res = citizen.get("/api/complaints/mine/")
    assert res.status_code == 403 and res.json()["code"] == "privacy_required"
    assert citizen.get("/api/privacy/my-data/").status_code == 200  # rights work before consent too
    assert citizen.post("/api/auth/privacy/", {"version": "1999-01-01"}, format="json").status_code == 400
    assert citizen.post("/api/auth/privacy/", {"version": VERSION}, format="json").status_code == 200
    assert citizen.get("/api/complaints/mine/").status_code == 200
    assert AuditLog.objects.filter(action="Privacy notice accepted").exists()
    assert login(world["officer"]).get("/api/complaints/").status_code == 200  # staff are not asked


def test_consent_given_on_the_sign_in_form(db, api, settings):
    settings.APP_MODE, settings.SMS_BACKEND = "demo", "console"
    code = api.post("/api/auth/otp/", {"phone": "98480 33441"}, format="json").json()["devCode"]
    res = api.post("/api/auth/otp/verify/", {"phone": "9848033441", "code": code, "acceptPrivacy": VERSION},
                   format="json").json()
    assert res["user"]["privacyVersion"] == VERSION
    assert User.objects.get(phone="+919848033441").privacy_accepted_at is not None


def test_download_my_data(world, login):
    world["citizen"].language = "te"
    world["citizen"].save()
    notify([world["citizen"]], "status", "Update on CP-AP-00001")
    ComplaintNote.objects.create(complaint_id=Complaint.objects.get(code="CP-AP-00001").id, author=world["officer"],
                                 author_name="K. Ravi Teja", author_role="officer", text="Team on the way",
                                 internal=False, created_at=timezone.now())
    ComplaintNote.objects.create(complaint_id=Complaint.objects.get(code="CP-AP-00001").id, author=world["officer"],
                                 author_name="K. Ravi Teja", author_role="officer", text="internal only",
                                 internal=True, created_at=timezone.now())
    res = login(world["citizen"]).get("/api/privacy/my-data/")
    assert res.status_code == 200 and "attachment" in res["Content-Disposition"]
    data = json.loads(res.content)
    assert data["profile"]["phone"] == world["citizen"].phone and data["profile"]["language"] == "te"
    assert {c["id"] for c in data["complaints"]} == {"CP-AP-00001", "CP-AP-00003"}
    assert [m["text"] for m in data["messagesOnYourComplaints"]] == ["Team on the way"]  # internal notes excluded
    assert data["notifications"][0]["title"] == "Update on CP-AP-00001"
    assert AuditLog.objects.filter(action="Personal data downloaded").exists()


def test_delete_my_account_keeps_complaints_without_the_person(world, login):
    citizen = world["citizen"]
    phone, name = citizen.phone, citizen.full_name
    StatusEvent.objects.filter(complaint__code="CP-AP-00001").update(by_name=name)
    notify([citizen], "status", "Hello")
    Message.objects.create(channel="sms", user=citizen, to=phone, template="closed", body="x", event_key="k1",
                           created_at=timezone.now(), next_attempt_at=timezone.now())
    client = login(citizen)
    assert client.post("/api/privacy/delete-account/", {"confirm": "yes"}, format="json").status_code == 400
    res = client.post("/api/privacy/delete-account/", {"confirm": "DELETE"}, format="json")
    assert res.status_code == 200 and res.json()["complaintsKept"] == 2

    citizen.refresh_from_db()
    assert not citizen.is_active and citizen.phone == "" and citizen.full_name == ""
    assert not citizen.has_usable_password() and citizen.email.endswith("@erased.invalid")
    c = Complaint.objects.get(code="CP-AP-00001")
    assert (c.citizen_id, c.citizen_name, c.citizen_phone) == (None, ANON, "") and c.personal_data_removed_at
    assert not StatusEvent.objects.filter(by_name=name).exists()
    assert not Notification.objects.filter(user=citizen).exists()
    assert Message.objects.get(event_key="k1").to != phone
    assert client.get("/api/complaints/mine/").status_code == 401  # signed out everywhere
    # someone else's complaint is untouched
    assert Complaint.objects.get(code="CP-AP-00002").citizen_name == "Ravi Kumar"


def test_staff_cannot_erase_themselves_here(world, login):
    assert login(world["officer"]).post("/api/privacy/delete-account/", {"confirm": "DELETE"},
                                        format="json").status_code == 403


def test_privacy_requests_have_a_90_day_deadline(world, login):
    citizen, admin = login(world["citizen"]), login(world["admin"])
    assert citizen.post("/api/privacy/requests/", {"kind": "correction", "details": "short"},
                        format="json").status_code == 400
    r = citizen.post("/api/privacy/requests/", {"kind": "correction", "details": "My name is spelt wrongly on "
                                                "CP-AP-00001"}, format="json").json()
    req = PrivacyRequest.objects.get(pk=r["id"])
    assert (req.due_at - req.created_at) == timedelta(days=90)
    assert Notification.objects.filter(user=world["admin"], kind="privacy").exists()
    assert len(login(world["other_citizen"]).get("/api/privacy/requests/").json()["requests"]) == 0  # own only
    assert admin.get("/api/privacy/requests/").json()["requests"][0]["person"] == "Lakshmi Prasanna"
    assert login(world["officer"]).post(f"/api/privacy/requests/{req.id}/resolve/", {}).status_code == 403
    res = admin.post(f"/api/privacy/requests/{req.id}/resolve/", {"status": "done",
                                                                   "response": "Corrected the name, thank you."},
                     format="json")
    assert res.status_code == 200 and res.json()["status"] == "done"
    assert Notification.objects.filter(user=world["citizen"], kind="privacy").exists()


def test_retention_job(world):
    now = timezone.now()
    old = now - timedelta(days=settings.PRIVACY_RETENTION_DAYS + 1)
    Complaint.objects.filter(code="CP-AP-00003").update(closed_at=old)  # closed long ago
    Complaint.objects.filter(code="CP-AP-00001").update(status="Closed", closed_at=now - timedelta(days=10))
    Message.objects.create(channel="sms", to="+91 98480 12345", template="closed", body="x", event_key="old",
                           created_at=now - timedelta(days=settings.MESSAGE_RETENTION_DAYS + 1), next_attempt_at=now)
    result = retention_job(now)
    assert result["complaintsAnonymised"] == 1 and result["messagesDeleted"] == 1
    assert Complaint.objects.get(code="CP-AP-00003").citizen_name == ANON
    assert Complaint.objects.get(code="CP-AP-00001").citizen_name == "Lakshmi Prasanna"  # recently closed: kept
    assert retention_job(now)["complaintsAnonymised"] == 0  # runs safely every night


@pytest.mark.parametrize("path", ["/api/privacy/my-data/", "/api/privacy/requests/"])
def test_privacy_endpoints_need_sign_in(api, path, db):
    assert api.get(path).status_code == 401
