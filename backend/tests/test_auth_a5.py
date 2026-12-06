"""Auth plan A5: confirming identity again before sensitive actions (step-up), the list of signed-in devices,
emails about account events, and sessions that stop working in a different browser."""

from datetime import timedelta

import pytest
from apps.notifications.models import Message
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import security as sec
from apps.accounts.models import UserSession
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db
CHROME_WIN = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0 Safari/537.36")
FIREFOX_ANDROID = "Mozilla/5.0 (Android 14; Mobile; rv:133.0) Gecko/133.0 Firefox/133.0"


def browser(user_agent=""):
    client = APIClient()
    if user_agent:
        client.defaults["HTTP_USER_AGENT"] = user_agent
    return client


def sign_in(client, user):
    res = client.post("/api/auth/login/", {"email": user.email, "password": PASSWORD}, format="json")
    assert res.status_code == 200, res.content
    return res


def go_stale(user):
    UserSession.objects.filter(user=user).update(reauth_at=timezone.now() - timedelta(minutes=30))


# ------------------------------------------------------------------ step-up
def test_export_needs_a_recent_sign_in(world):
    officer = world["officer"]
    client = browser()
    sign_in(client, officer)
    assert client.get("/api/complaints/export/").status_code == 200  # just signed in: fine
    go_stale(officer)
    res = client.get("/api/complaints/export/")
    assert res.status_code == 403 and res.json()["code"] == "reauth_required"
    assert res.json()["methods"] == ["password"]
    assert client.post("/api/auth/reauth/", {"password": "wrong-password"}, format="json").status_code == 400
    ok = client.post("/api/auth/reauth/", {"password": PASSWORD}, format="json")
    assert ok.status_code == 200 and ok.json()["confirmedUntil"]
    assert client.get("/api/complaints/export/").status_code == 200


def test_staff_with_a_second_step_confirm_with_it_too(make_user, login):
    import time

    user = make_user("officer", email="su1@test.in")
    client = login(user)
    secret = client.get("/api/auth/mfa/").json()["secret"]
    client.post("/api/auth/mfa/", {"code": sec.totp_now(secret)}, format="json")
    go_stale(user)
    asked = client.post("/api/auth/recovery-codes/")
    assert asked.status_code == 403 and asked.json()["methods"] == ["password", "totp"]
    assert client.post("/api/auth/reauth/", {"password": PASSWORD}, format="json").status_code == 400
    code = sec.totp_now(secret, time.time() + 30)
    assert client.post("/api/auth/reauth/", {"password": PASSWORD, "code": code}, format="json").status_code == 200
    assert client.post("/api/auth/recovery-codes/").status_code == 200


def test_staff_changes_and_settings_need_a_recent_sign_in(world, login):
    admin = login(world["admin"])
    go_stale(world["admin"])
    assert admin.put("/api/config/", {}, format="json").json()["code"] == "reauth_required"
    assert admin.post("/api/users/", {"name": "X", "email": "x@test.in", "role": "field"},
                      format="json").json()["code"] == "reauth_required"
    assert admin.get("/api/users/").status_code == 200  # reading needs no confirmation


def test_citizens_confirm_with_an_sms_code(api, settings):
    settings.APP_MODE, settings.SMS_BACKEND = "demo", "console"
    code = api.post("/api/auth/otp/", {"phone": "9848044441"}, format="json").json()["devCode"]
    api.post("/api/auth/otp/verify/", {"phone": "9848044441", "code": code}, format="json")
    citizen = UserSession.objects.get(user__phone="+919848044441").user
    go_stale(citizen)
    asked = api.get("/api/privacy/my-data/")
    assert asked.status_code == 403 and asked.json()["methods"] == ["sms"]
    sent = api.post("/api/auth/reauth/options/", {"method": "sms"}, format="json").json()
    assert api.post("/api/auth/reauth/", {"smsCode": "000000"}, format="json").status_code == 400
    assert api.post("/api/auth/reauth/", {"smsCode": sent["devCode"]}, format="json").status_code == 200
    assert api.get("/api/privacy/my-data/").status_code == 200


def test_bearer_tokens_use_the_time_of_sign_in(token_api, world):
    access = token_api.post("/api/auth/login/", {"email": world["officer"].email, "password": PASSWORD},
                            format="json").json()["access"]
    assert token_api.get("/api/complaints/export/", HTTP_AUTHORIZATION=f"Bearer {access}").status_code == 200


# ------------------------------------------------------------------ devices
def test_my_devices_and_signing_one_out(make_user):
    user = make_user("reviewer", email="dv1@test.in")
    laptop, phone = browser(CHROME_WIN), browser(FIREFOX_ANDROID)
    sign_in(laptop, user)
    sign_in(phone, user)
    devices = laptop.get("/api/auth/sessions/").json()
    assert {d["device"] for d in devices} == {"Chrome on Windows", "Firefox on Android"}
    assert [d["current"] for d in devices if d["device"] == "Chrome on Windows"] == [True]
    other = next(d for d in devices if not d["current"])
    assert laptop.delete(f"/api/auth/sessions/{other['id']}/").status_code == 204
    assert phone.get("/api/auth/me/").status_code == 401
    assert laptop.get("/api/auth/me/").status_code == 200


def test_admin_sees_and_ends_a_staff_members_sessions(world, make_user, login):
    worker = make_user("field", email="dv2@test.in", staff_code="U950", department=world["field"].department)
    phone = browser(FIREFOX_ANDROID)
    sign_in(phone, worker)
    admin = login(world["admin"])
    assert [s["device"] for s in admin.get("/api/users/U950/sessions/").json()] == ["Firefox on Android"]
    assert admin.post("/api/users/U950/sign-out/").status_code == 204
    assert phone.get("/api/auth/me/").status_code == 401


def test_a_copied_cookie_does_not_work_in_another_browser(make_user):
    user = make_user("officer", email="dv3@test.in")
    real = browser(CHROME_WIN)
    key = sign_in(real, user).cookies["cp_session"].value
    thief = browser(FIREFOX_ANDROID)
    thief.cookies["cp_session"] = key
    assert thief.get("/api/auth/me/").status_code == 401
    assert UserSession.objects.get(user=user).revoked_reason == "used from a different device"


# ------------------------------------------------------------------ emails about the account
def test_new_device_and_password_change_are_emailed(make_user):
    user = make_user("officer", email="ravi@gvmc.gov.in")
    sign_in(browser(CHROME_WIN), user)
    assert not Message.objects.filter(template="new_device").exists()  # the first device ever
    sign_in(browser(CHROME_WIN), user)
    assert not Message.objects.filter(template="new_device").exists()  # seen before
    phone = browser(FIREFOX_ANDROID)
    sign_in(phone, user)
    msg = Message.objects.get(template="new_device")
    assert msg.to == user.email and "Firefox on Android" in msg.subject
    phone.post("/api/auth/password/change/", {"current": PASSWORD, "new": "Monsoon-Drains-2026!"}, format="json")
    assert Message.objects.filter(template="password_changed", to=user.email).exists()
