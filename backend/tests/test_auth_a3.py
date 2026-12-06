"""Auth plan A3: waits and a proof-of-work check instead of a hard lock, IP blocks, the daily lock with an email,
SMS abuse limits (per number, per IP, site budget), codes tied to the browser that asked, sign-in metrics."""

import base64
import json

import pytest
from apps.core.models import AuditLog
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts import abuse, altcha
from apps.accounts.models import User
from apps.core import metrics
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _fast(settings, monkeypatch):
    settings.ALTCHA_MAXNUMBER = 2000  # quick to solve in tests
    settings.REDIS_URL = ""  # metrics counted in memory
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {
        **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], "login": "10000/min", "otp": "10000/hour"}}
    # ScopedRateThrottle binds THROTTLE_RATES at import time, so update it directly for tests.
    monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "login", "10000/min")
    monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "otp", "10000/hour")
    metrics.reset()


def sign_in(client, email, password=PASSWORD, ip="198.51.100.7", **extra):
    return client.post("/api/auth/login/", {"email": email, "password": password, **extra}, format="json",
                       HTTP_X_REAL_IP=ip)


def fail(client, email, times, ip="198.51.100.7"):
    for _ in range(times):
        cache.delete(abuse._keys(email, ip)["wait"])  # skip the waiting in tests
        res = client.post("/api/auth/login/", {"email": email, "password": "wrong-password", **_solved(client)},
                          format="json", HTTP_X_REAL_IP=ip)
        assert res.status_code in (401, 423, 429), res.content


def _solved(_client):
    return {"altcha": altcha.solve(altcha.create())}


# ------------------------------------------------------------------ the proof-of-work check
def test_challenge_solution_works_once_and_must_be_right():
    challenge = altcha.create()
    good = altcha.solve(challenge)
    assert altcha.verify(good) and not altcha.verify(good)  # no replay
    bad = json.loads(base64.b64decode(altcha.solve(altcha.create())))
    bad["number"] += 1
    assert not altcha.verify(base64.b64encode(json.dumps(bad).encode()).decode())
    forged = altcha.create() | {"signature": "0" * 64}
    assert not altcha.verify(altcha.solve(forged))
    assert not altcha.verify("not base64 at all")


# ------------------------------------------------------------------ staff sign-in
def test_failures_bring_a_wait_and_then_the_check_not_a_lock(api, make_user):
    user = make_user("commissioner", email="boss@test.in")
    for _ in range(5):
        assert sign_in(api, user.email, "wrong-password").status_code == 401
    wait = sign_in(api, user.email)
    assert wait.status_code == 429 and wait.json()["code"] == "slow_down" and wait.json()["retryAfter"] >= 1
    cache.delete(abuse._keys(user.email, "198.51.100.7")["wait"])
    asked = sign_in(api, user.email)
    assert asked.status_code == 401 and asked.json()["code"] == "challenge_required"
    res = sign_in(api, user.email, altcha=altcha.solve(asked.json()["challenge"]))
    assert res.status_code == 200  # the real owner gets in: an attacker cannot lock the Commissioner out
    user.refresh_from_db()
    assert user.locked_until is None


def test_unknown_emails_behave_like_real_ones(api, make_user):
    make_user("officer", email="real@test.in")
    answers = []
    for email in ("real@test.in", "ghost@test.in"):
        first = [sign_in(api, email, "wrong-password").json() for _ in range(5)]
        answers.append((first, sign_in(api, email).json()["code"]))
    assert answers[0] == answers[1]  # same messages, same wait: nothing shows which email has an account
    assert answers[0][1] == "slow_down"


def test_many_failures_from_one_address_need_the_check_then_block_it(api, make_user):
    make_user("officer", email="victim@test.in")
    ip = "203.0.113.50"
    for n in range(20):  # credential stuffing: one try each for many emails
        sign_in(api, f"user{n}@test.in", "wrong-password", ip=ip)
    asked = sign_in(api, "victim@test.in", ip=ip)
    assert asked.json()["code"] == "challenge_required"
    for n in range(80):
        api.post("/api/auth/login/", {"email": f"more{n}@test.in", "password": "x", **_solved(api)}, format="json",
                 HTTP_X_REAL_IP=ip)
    blocked = sign_in(api, "victim@test.in", ip=ip)
    assert blocked.status_code == 429 and blocked.json()["code"] == "ip_blocked"
    assert sign_in(api, "victim@test.in", ip="198.51.100.20").status_code == 200  # other addresses unaffected


def test_twenty_failures_in_a_day_lock_for_an_hour_and_tell_people(api, world, settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    officer = world["officer"]
    officer.email = "ravi.teja@gvmc.gov.in"
    officer.save()
    fail(api, officer.email, 20)
    locked = sign_in(api, officer.email, altcha=altcha.solve(altcha.create()))
    assert locked.status_code == 423 and locked.json()["code"] == "locked"
    officer.refresh_from_db()
    assert officer.locked_until is not None
    assert AuditLog.objects.filter(action="Account locked", actor=officer).exists()
    from apps.notifications.models import Message, Notification

    assert Message.objects.filter(to=officer.email, template="account_locked").exists()
    assert Notification.objects.filter(user=world["admin"], title="Account locked").exists()


def test_reset_link_unlocks(api, make_user):
    user = make_user("reviewer", email="locked@test.in")
    fail(api, user.email, 20)
    assert sign_in(api, user.email, altcha=altcha.solve(altcha.create())).status_code == 423
    abuse.unlock(user.email)
    user.locked_until = None
    user.save()
    assert sign_in(api, user.email, ip="198.51.100.20").status_code == 200


def test_wrong_second_step_counts_as_a_failure(api, make_user, login):
    from apps.accounts import security as sec

    user = make_user("officer", email="mfa3@test.in")
    client = login(user)
    secret = client.get("/api/auth/mfa/").json()["secret"]
    client.post("/api/auth/mfa/", {"code": sec.totp_now(secret)}, format="json")
    for _ in range(5):
        ticket = sign_in(api, user.email).json()["mfaTicket"]
        api.post("/api/auth/login/mfa/", {"mfaTicket": ticket, "code": "000000"}, format="json",
                 HTTP_X_REAL_IP="198.51.100.7")
    assert sign_in(api, user.email).json()["code"] == "slow_down"
    assert AuditLog.objects.filter(details__contains="the password was right").count() == 5


# ------------------------------------------------------------------ SMS codes
def otp(client, phone, ip="198.51.100.9", **extra):
    return client.post("/api/auth/otp/", {"phone": phone, **extra}, format="json", HTTP_X_REAL_IP=ip)


def test_third_code_from_one_address_needs_the_check(api, settings):
    settings.APP_MODE, settings.SMS_BACKEND = "demo", "console"
    assert otp(api, "9848011111").status_code == 200
    assert otp(api, "9848011112").status_code == 200
    asked = otp(api, "9848011113")
    assert asked.status_code == 401 and asked.json()["code"] == "challenge_required"
    assert otp(api, "9848011113", altcha=altcha.solve(asked.json()["challenge"])).status_code == 200


def test_daily_limit_per_number_and_site_budget(api, settings):
    settings.APP_MODE, settings.SMS_BACKEND = "demo", "console"
    settings.OTP_CHALLENGE_AFTER, settings.OTP_PER_NUMBER_DAY, settings.SMS_DAILY_LIMIT = 1000, 2, 3
    from apps.accounts.models import OneTimeCode

    assert otp(api, "9848022221").status_code == 200
    OneTimeCode.objects.all().delete()  # step past the 15-minute rule
    assert otp(api, "9848022221").status_code == 200
    OneTimeCode.objects.all().delete()
    third = otp(api, "9848022221")
    assert third.status_code == 429 and third.json()["code"] == "otp_daily"
    assert otp(api, "9848022222").status_code == 200  # 3rd text today for the site
    over = otp(api, "9848022223")
    assert over.status_code == 503 and over.json()["code"] == "sms_budget"


def test_code_works_only_in_the_browser_that_asked(settings):
    settings.APP_MODE, settings.SMS_BACKEND = "demo", "console"
    phone_browser, attacker = APIClient(), APIClient()
    code = otp(phone_browser, "9848033331").json()["devCode"]
    stolen = attacker.post("/api/auth/otp/verify/", {"phone": "9848033331", "code": code}, format="json")
    assert stolen.status_code == 400 and stolen.json()["code"] == "otp_other_device"
    ok = phone_browser.post("/api/auth/otp/verify/", {"phone": "9848033331", "code": code}, format="json")
    assert ok.status_code == 200
    assert User.objects.filter(phone="+919848033331").exists()


# ------------------------------------------------------------------ metrics
def test_sign_in_events_are_counted(api, make_user, settings):
    settings.METRICS_TOKEN = "tok-123"
    user = make_user("officer", email="m1@test.in")
    sign_in(api, user.email, "wrong-password")
    sign_in(api, user.email)
    text = api.get("/api/metrics/", HTTP_AUTHORIZATION="Bearer tok-123").content.decode()
    assert 'civicpulse_auth_events_total{event="login_fail"} 1' in text
    assert 'civicpulse_auth_events_total{event="login_ok"} 1' in text
    assert "civicpulse_sms_budget_limit" in text
