"""
Notifications (phase P4): SMS to citizens and email to staff through an outbox with retries, preferences, Telugu,
the MSG91 gateway call, sign-in codes and the daily digest.

"Done when": every status change produces exactly one message per recipient, visible in the outbox log,
and a failed gateway call is retried.
"""

import io
import json
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.complaints.models import Complaint
from apps.notifications import channels, outbox
from apps.notifications.models import Message, Notification, Preference
from apps.notifications.services import notify


def sms(template=None, **filters):
    qs = Message.objects.filter(channel="sms", **filters)
    return qs.filter(template=template) if template else qs


@pytest.fixture
def two_reporters(world):
    """CP-AP-00001 (world['citizen'], has a phone) plus a merged duplicate from a second citizen with a phone."""
    world["other_citizen"].phone = "+91 90000 11111"
    world["other_citizen"].save()
    main = Complaint.objects.get(code="CP-AP-00001")
    Complaint.objects.filter(code="CP-AP-00002").update(duplicate_of=main, status="Merged")
    return world


def test_every_status_change_sends_one_message_per_recipient(two_reporters, login):
    w = two_reporters
    officer, field, reviewer = login(w["officer"]), login(w["field"]), login(w["reviewer"])

    officer.post("/api/complaints/CP-AP-00001/assign/", {"staff": "B. Suresh Kumar"}, format="json")
    assert sms("assigned").count() == 2  # both reporters, once each
    assert set(sms("assigned").values_list("to", flat=True)) == {"+919848012345", "+919000011111"}
    job_mail = Message.objects.get(channel="email", template="assigned")  # the field worker's new-job email
    assert job_mail.to == w["field"].email and "CP-AP-00001" in job_mail.body

    field.post("/api/complaints/CP-AP-00001/status/", {"status": "In Progress"})
    assert sms().count() == 2  # "work started" is shown in the app only, no SMS
    field.post("/api/complaints/CP-AP-00001/status/", {"status": "Resolved"})
    reviewer.post("/api/complaints/CP-AP-00001/status/", {"status": "Closed"})
    for template in ("resolved", "closed"):
        assert sms(template).count() == 2, template
    assert "/app/track?id=CP-AP-00001" in sms("closed").first().body

    # sending the same notifications through the outbox again does not create copies
    again = list(Notification.objects.filter(kind="status", title="CP-AP-00001 closed"))
    outbox.fan_out(again, [w["citizen"], w["other_citizen"]], "status", ("closed", {}))
    assert sms("closed").count() == 2

    # everything is visible in the admin's outbox log, phone numbers masked
    log = login(w["admin"]).get("/api/notifications/outbox/?channel=sms").json()
    assert log["counts"]["queued"] == Message.objects.filter(status="queued").count()
    assert len(log["items"]) == 6 and all("•" in m["to"] for m in log["items"])
    assert login(w["officer"]).get("/api/notifications/outbox/").status_code == 403

    result = outbox.deliver_pending()
    assert result["sent"] == Message.objects.count() and result["stillQueued"] == 0


def test_failed_gateway_call_is_retried(world, monkeypatch, login):
    calls = []

    def flaky(to, key, language, text, variables):
        calls.append(to)
        if len(calls) == 1:
            raise channels.SendError("Gateway HTTP 503")
        return "req-123"

    monkeypatch.setattr(channels, "send_sms", flaky)
    m = outbox.queue_sms(to="+91 98480 12345", template="assigned", values={"code": "CP-AP-1", "link": "x"},
                         event_key="test:retry")
    now = timezone.now()
    assert outbox.deliver_pending(now=now)["failedAttempts"] == 1
    m.refresh_from_db()
    assert (m.status, m.attempts, m.last_error) == ("queued", 1, "Gateway HTTP 503")
    assert m.next_attempt_at == now + timedelta(minutes=1)
    assert outbox.deliver_pending(now=now + timedelta(seconds=30))["sent"] == 0  # not due yet
    assert outbox.deliver_pending(now=now + timedelta(minutes=2))["sent"] == 1
    m.refresh_from_db()
    assert (m.status, m.attempts, m.provider_ref) == ("sent", 2, "req-123") and len(calls) == 2


def test_gives_up_after_five_attempts_and_admin_can_retry(world, monkeypatch, login):
    def down(*args):
        raise channels.SendError("Gateway unreachable")

    monkeypatch.setattr(channels, "send_sms", down)
    m = outbox.queue_sms(to="+91 98480 12345", template="closed", values={"code": "CP-AP-1", "link": "x"},
                         event_key="test:down")
    t = timezone.now()
    for _ in range(outbox.MAX_ATTEMPTS):
        outbox.deliver_pending(now=t)
        t += timedelta(hours=2)
    m.refresh_from_db()
    assert (m.status, m.attempts) == ("failed", outbox.MAX_ATTEMPTS)

    admin = login(world["admin"])
    res = admin.post(f"/api/notifications/outbox/{m.id}/retry/")
    assert res.status_code == 200 and res.json()["status"] == "queued"
    assert admin.post(f"/api/notifications/outbox/{m.id}/retry/").status_code == 400  # only failed ones


def test_permanent_errors_are_not_retried(world, settings):
    settings.SMS_BACKEND, settings.MSG91_AUTH_KEY, settings.SMS_TEMPLATE_IDS = "msg91", "key", {}
    m = outbox.queue_sms(to="+91 98480 12345", template="closed", values={"code": "CP-AP-1", "link": "x"},
                         event_key="test:no-template")
    outbox.deliver_pending()
    m.refresh_from_db()
    assert m.status == "failed" and m.attempts == 1 and "DLT template" in m.last_error


def test_msg91_request(world, settings, monkeypatch):
    settings.SMS_BACKEND, settings.MSG91_AUTH_KEY = "msg91", "secret-key"
    settings.SMS_TEMPLATE_IDS = {"assigned": {"en": "tpl-en", "te": "tpl-te"}}
    seen = {}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b'{"type": "success", "message": "3567686a6c33"}'

    def fake_urlopen(req, timeout):
        seen["url"], seen["headers"], seen["body"] = req.full_url, dict(req.headers), json.loads(req.data)
        return Reply()

    monkeypatch.setattr(channels.urllib.request, "urlopen", fake_urlopen)
    ref = channels.send_sms("+91 98480 12345", "assigned", "te", "…", ["CP-AP-00001", "https://x/track"])
    assert ref == "3567686a6c33" and seen["url"] == settings.MSG91_URL
    assert seen["headers"]["Authkey"] == "secret-key"
    assert seen["body"] == {"template_id": "tpl-te", "short_url": "0", "recipients": [
        {"mobiles": "919848012345", "VAR1": "CP-AP-00001", "VAR2": "https://x/track"}]}


def test_preferences_and_telugu(world, login):
    citizen = login(world["citizen"])
    assert citizen.get("/api/notifications/preferences/").json() == {"sms": True, "email": True, "dailyDigest": True}
    assert citizen.put("/api/notifications/preferences/", {"sms": False}, format="json").json()["sms"] is False
    c = Complaint.objects.get(code="CP-AP-00001")
    notify([world["citizen"]], "status", "Closed", complaint=c, sms=("closed", {}))
    assert sms().count() == 0 and Notification.objects.filter(user=world["citizen"]).count() == 1  # bell still works

    Preference.objects.filter(user=world["citizen"]).update(sms=True)
    world["citizen"].language = "te"
    world["citizen"].save()
    notify([world["citizen"]], "status", "Closed", complaint=c, sms=("closed", {}))
    m = sms("closed").get()
    assert m.language == "te" and "ఫిర్యాదు" in m.body and "CP-AP-00001" in m.body


def test_staff_email_follows_preferences(world, login):
    Preference.objects.create(user=world["reviewer"], email=False)
    login(world["officer"]).post("/api/complaints/CP-AP-00001/escalate/", {"reason": "Busy road"}, format="json")
    assert Notification.objects.filter(user=world["reviewer"], kind="escalation").exists()
    assert not Message.objects.filter(channel="email", user=world["reviewer"]).exists()


def test_citizen_and_walk_in_get_received_sms(world, login):
    body = {"category": "pothole", "lat": 17.76, "lng": 83.24, "description": "Deep pothole near the temple gate"}
    code = login(world["citizen"]).post("/api/complaints/", body, format="json").json()["id"]
    assert sms("received", complaint__code=code).get().to == "+919848012345"
    walk_in = {**body, "citizen_name": "Appa Rao", "citizen_phone": "9876501234"}
    code = login(world["officer"]).post("/api/complaints/", walk_in, format="json").json()["id"]
    m = sms("received", complaint__code=code).get()
    assert m.to == "9876501234" and m.user is None and "Pothole" in m.body


def test_sign_in_code_is_sent_but_never_stored(db, api, settings):
    settings.APP_MODE, settings.SMS_BACKEND = "demo", "console"
    res = api.post("/api/auth/otp/", {"phone": "98480 22339", "language": "te"}, format="json").json()
    m = sms("otp").get()
    assert m.status == "sent" and m.language == "te"
    assert res["devCode"] not in m.body and "••••••" in m.body and m.variables == ["••••••"]


def test_gateway_down_during_sign_in(db, api, settings, monkeypatch):
    settings.APP_MODE = "demo"

    def down(*args):
        raise channels.SendError("Gateway unreachable")

    monkeypatch.setattr(channels, "send_sms", down)
    assert api.post("/api/auth/otp/", {"phone": "98480 22340"}, format="json").status_code == 503
    assert sms("otp").get().status == "failed"


def test_daily_digest_once_a_day(world):
    notify([world["officer"]], "new", "New complaint CP-AP-00009 in Madhurawada")
    notify([world["officer"]], "status", "Another update")
    now = timezone.now()
    assert outbox.daily_digest(now=now)["digests"] == 1
    assert outbox.daily_digest(now=now)["digests"] == 0  # same day: not again
    mail = Message.objects.get(template="digest")
    assert mail.to == world["officer"].email and "CP-AP-00009" in mail.body and "2 unread" in mail.body
    assert not Message.objects.filter(template="digest", user=world["citizen"]).exists()  # staff only


class _Reply:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.body


def test_fast2sms_sends_sign_in_codes_on_its_otp_route(settings, monkeypatch):
    settings.SMS_BACKEND, settings.FAST2SMS_API_KEY, settings.SMS_REAL_NUMBERS = "fast2sms", "f2s-key", ()
    seen = {}

    def fake_urlopen(req, timeout):
        seen["url"], seen["headers"], seen["body"] = req.full_url, dict(req.headers), json.loads(req.data)
        return _Reply(b'{"return": true, "request_id": "lwdtp7cjyqxvfe9", "message": ["SMS sent successfully."]}')

    monkeypatch.setattr(channels.urllib.request, "urlopen", fake_urlopen)
    ref = channels.send_sms("+91 98480 12345", "otp", "te", "…", ["482913"])
    assert ref == "lwdtp7cjyqxvfe9" and seen["url"] == settings.FAST2SMS_URL
    assert seen["headers"]["Authorization"] == "f2s-key"
    assert seen["body"] == {"route": "otp", "variables_values": "482913", "numbers": "9848012345"}


def test_fast2sms_refuses_other_texts_and_explains_errors(settings, monkeypatch):
    settings.SMS_BACKEND, settings.FAST2SMS_API_KEY, settings.SMS_REAL_NUMBERS = "fast2sms", "f2s-key", ()
    with pytest.raises(channels.SendError) as no:
        channels.send_sms("+919848012345", "assigned", "en", "…", ["CP-AP-1", "x"])
    assert no.value.retry is False and "sign-in codes only" in str(no.value)

    def kyc_missing(req, timeout):
        raise channels.urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(
            b'{"return": false, "status_code": 996, "message": "Before using OTP SMS API, complete KYC."}'))

    monkeypatch.setattr(channels.urllib.request, "urlopen", kyc_missing)
    with pytest.raises(channels.SendError) as kyc:
        channels.send_sms("+919848012345", "otp", "en", "…", ["482913"])
    assert kyc.value.retry is False and "complete KYC" in str(kyc.value)


def test_only_listed_numbers_get_real_texts_while_testing(db, settings, monkeypatch, api):
    settings.SMS_BACKEND, settings.FAST2SMS_API_KEY = "fast2sms", "f2s-key"
    settings.SMS_REAL_NUMBERS = ("98480 12345",)
    settings.APP_MODE = "demo"
    calls = []
    monkeypatch.setattr(channels.urllib.request, "urlopen", lambda req, timeout: calls.append(req) or _Reply(
        b'{"return": true, "request_id": "r1"}'))
    assert channels.real_sms("+919848012345") and not channels.real_sms("+919848099999")
    mine = api.post("/api/auth/otp/", {"phone": "9848012345"}, format="json", HTTP_X_REAL_IP="198.51.100.31")
    assert mine.status_code == 200 and "devCode" not in mine.json() and len(calls) == 1  # a real text
    demo = APIClient().post("/api/auth/otp/", {"phone": "9848099999"}, format="json",
                            HTTP_X_REAL_IP="198.51.100.32")
    assert demo.status_code == 200 and demo.json()["devCode"] and len(calls) == 1  # log only, code on screen
