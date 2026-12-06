"""Production phase P2: lockout, two-step sign-in, setup/reset links, forced password change, signing out,
citizen SMS sign-in and officer ward scoping."""

import re
import time

import pytest
from django.core import mail
from django.utils import timezone

from apps.accounts import security as sec
from apps.accounts.models import OneTimeCode, User
from apps.complaints.models import Complaint
from tests.conftest import PASSWORD


@pytest.fixture
def api(token_api):
    """These tests check token behaviour (machine clients): no cookie session, tokens in the sign-in answer."""
    return token_api

pytestmark = pytest.mark.django_db
STRONG = "Monsoon-Drains-2026!"


def sign_in(api, email, password=PASSWORD, **extra):
    return api.post("/api/auth/login/", {"email": email, "password": password, **extra}, format="json")


def bearer(api, access):
    api.credentials(HTTP_AUTHORIZATION="Bearer " + access)
    return api


# ------------------------------------------------------------------ helpers
def test_totp_rfc6238_vectors():
    import base64

    secret = base64.b32encode(b"12345678901234567890").decode()
    assert sec.totp_now(secret, 59) == "287082" and sec.totp_now(secret, 1111111109) == "081804"
    assert sec.totp_matches(secret, "287 082", at=59) and not sec.totp_matches(secret, "123456", at=59)


@pytest.mark.parametrize("raw,phone", [("98480 22338", "+919848022338"), ("+91-98480-22338", "+919848022338"),
                                       ("098480 22338", "+919848022338"), ("12345", None), ("5848022338", None)])
def test_phone_numbers(raw, phone):
    assert sec.normalize_phone(raw) == phone


# ------------------------------------------------------------------ lockout
def test_failures_slow_down_instead_of_locking(api, make_user, settings):
    """Auth plan A3 replaced the 15-minute lock after 5 failures (anyone could lock anyone out) with waits and a
    proof-of-work check; the full rules are tested in test_auth_a3.py."""
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {
        **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], "login": "1000/min"}}
    user = make_user("officer", email="lock@test.in")
    assert [sign_in(api, user.email, "bad").status_code for _ in range(5)] == [401] * 5
    res = sign_in(api, user.email)  # right password, but too soon after the failures
    assert res.status_code == 429 and res.json()["code"] == "slow_down"


# ------------------------------------------------------------------ two-step sign-in
def test_two_step_sign_in(api, make_user, login):
    user = make_user("officer", email="mfa@test.in")
    client = login(user)
    setup = client.get("/api/auth/mfa/").json()
    assert setup["enabled"] is False and setup["uri"].startswith("otpauth://totp/")
    assert client.post("/api/auth/mfa/", {"code": "000000"}, format="json").status_code == 400
    assert client.post("/api/auth/mfa/", {"code": sec.totp_now(setup["secret"])}, format="json").json()["mfaEnabled"]

    first = sign_in(api, user.email).json()
    assert first["mfaRequired"] and "access" not in first
    wrong = api.post("/api/auth/login/mfa/", {"mfaTicket": first["mfaTicket"], "code": "000000"}, format="json")
    assert wrong.status_code == 400
    # the code used to switch two-step on is spent (auth plan A1): sign in with the next 30-second code
    res = api.post("/api/auth/login/mfa/", {"mfaTicket": first["mfaTicket"],
                                            "code": sec.totp_now(setup["secret"], time.time() + 30)}, format="json")
    assert res.status_code == 200 and res.json()["access"]


def test_required_two_step_blocks_other_pages_until_set_up(api, make_user, settings, world):
    settings.MFA_REQUIRED_ROLES = ("admin",)
    settings.MFA_POLICY_START = timezone.localdate().isoformat()
    admin = world["admin"]
    tokens = sign_in(api, admin.email).json()
    assert tokens["user"]["mfaSetupRequired"] is True
    client = bearer(api, tokens["access"])
    res = client.get("/api/complaints/")
    assert res.status_code == 403 and res.json()["code"] == "mfa_setup_required"
    assert client.get("/api/auth/me/").status_code == 200  # account pages still work
    secret = client.get("/api/auth/mfa/").json()["secret"]
    client.post("/api/auth/mfa/", {"code": sec.totp_now(secret)}, format="json")
    assert client.get("/api/complaints/").status_code == 200
    assert client.delete("/api/auth/mfa/", {"code": sec.totp_now(secret)}, format="json").status_code == 400


# ------------------------------------------------------------------ passwords
def test_forced_password_change(api, make_user):
    user = make_user("field", email="new@test.in", must_change_password=True)
    tokens = sign_in(api, user.email).json()
    client = bearer(api, tokens["access"])
    assert client.get("/api/complaints/").json()["code"] == "password_change_required"
    weak = client.post("/api/auth/password/change/", {"current": PASSWORD, "new": "password1"}, format="json")
    assert weak.status_code == 400
    time.sleep(1.1)  # token times have whole seconds
    res = client.post("/api/auth/password/change/", {"current": PASSWORD, "new": STRONG}, format="json")
    assert res.status_code == 200
    user.refresh_from_db()
    assert not user.must_change_password and user.check_password(STRONG)
    old = bearer(api, tokens["access"]).get("/api/auth/me/")
    assert old.status_code == 401  # the token from before the change is signed out
    assert bearer(api, res.json()["access"]).get("/api/complaints/").status_code == 200


def test_reset_link_by_email(api, make_user, settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    user = make_user("reviewer", email="rev@test.in")
    assert api.post("/api/auth/password/reset/", {"email": "nobody@test.in"}, format="json").status_code == 200
    assert len(mail.outbox) == 0  # same answer, no email for unknown addresses
    api.post("/api/auth/password/reset/", {"email": "REV@test.in"}, format="json")
    token = re.search(r"token=([\w-]+)", mail.outbox[0].body).group(1)
    assert api.get(f"/api/auth/password/set/?token={token}").json()["email"] == "rev@test.in"
    weak = api.post("/api/auth/password/set/", {"token": token, "password": "12345678"}, format="json")
    assert weak.status_code == 400
    assert api.post("/api/auth/password/set/", {"token": token, "password": STRONG}, format="json").status_code == 200
    assert api.post("/api/auth/password/set/", {"token": token, "password": STRONG}, format="json").status_code == 400
    assert sign_in(api, user.email, STRONG).status_code == 200


def test_new_staff_get_a_setup_link_in_production(world, login, settings):
    settings.APP_MODE = "production"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    res = login(world["admin"]).post("/api/users/", {"name": "P. Sravani", "email": "sravani@gvmc.test",
                                                     "role": "field", "department": "roads"}, format="json")
    assert res.status_code == 201, res.content
    link = res.json()["setupLink"]
    assert "account/setup?token=" in link and link in mail.outbox[0].body
    assert not User.objects.get(email="sravani@gvmc.test").has_usable_password()


# ------------------------------------------------------------------ signing out
def test_sign_out_this_device_and_everywhere(api, make_user):
    user = make_user("officer", email="out@test.in")
    a, b = sign_in(api, user.email).json(), sign_in(api, user.email).json()
    assert api.post("/api/auth/logout/", {"refresh": a["refresh"]}, format="json").status_code == 204
    assert api.post("/api/auth/refresh/", {"refresh": a["refresh"]}, format="json").status_code == 401
    time.sleep(1.1)  # token times have whole seconds
    assert bearer(api, b["access"]).post("/api/auth/logout-all/").status_code == 204
    api.credentials()
    assert bearer(api, b["access"]).get("/api/auth/me/").status_code == 401
    api.credentials()
    assert api.post("/api/auth/refresh/", {"refresh": b["refresh"]}, format="json").status_code == 401


def test_deactivated_user_is_signed_out(world, login, make_user):
    staff = make_user("field", email="leaver@test.in", staff_code="U777", department=world["field"].department)
    client = login(staff)
    time.sleep(1.1)
    assert login(world["admin"]).patch("/api/users/U777/", {"active": False}, format="json").status_code == 200
    assert client.get("/api/auth/me/").status_code == 401


# ------------------------------------------------------------------ citizens: SMS code
def test_citizen_signs_in_with_sms_code(api, settings):
    settings.APP_MODE, settings.SMS_BACKEND = "demo", "console"
    sent = api.post("/api/auth/otp/", {"phone": "98480 22338"}, format="json").json()
    assert sent["sent"] and sent["phone"].endswith("2338") and len(sent["devCode"]) == 6
    wrong = api.post("/api/auth/otp/verify/", {"phone": "9848022338", "code": "000000"}, format="json")
    assert wrong.status_code == 400 and "2 attempts left" in wrong.json()["detail"]
    res = api.post("/api/auth/otp/verify/", {"phone": "+91 98480 22338", "code": sent["devCode"]}, format="json")
    body = res.json()
    assert res.status_code == 200 and body["isNew"] and body["user"]["role"] == "citizen"
    client = bearer(api, body["access"])
    assert client.patch("/api/auth/me/", {"name": "S. Lakshmi"}, format="json").json()["name"] == "S. Lakshmi"
    again = api.post("/api/auth/otp/verify/", {"phone": "9848022338", "code": sent["devCode"]}, format="json")
    assert again.status_code == 400  # a code works once
    assert User.objects.filter(role="citizen", phone="+919848022338").count() == 1


def test_sms_codes_are_limited(api, settings):
    settings.APP_MODE = "production"
    settings.OTP_CHALLENGE_AFTER = 100  # the proof-of-work check is tested in test_auth_a3.py
    for _ in range(3):
        res = api.post("/api/auth/otp/", {"phone": "9000000001"}, format="json")
        assert res.status_code == 200 and "devCode" not in res.json()  # never shown in production
    assert api.post("/api/auth/otp/", {"phone": "9000000001"}, format="json").status_code == 429
    entry = OneTimeCode.objects.filter(phone="+919000000001").first()
    for _ in range(3):
        api.post("/api/auth/otp/verify/", {"phone": "9000000001", "code": "111111"}, format="json")
    entry.refresh_from_db()
    assert entry.used_at is not None  # burnt after three wrong tries


# ------------------------------------------------------------------ officer ward scoping
def test_officer_sees_only_own_wards(world, login, settings):
    settings.OFFICER_WARD_SCOPING = True
    officer = world["officer"]
    officer.wards.set([1])
    client = login(officer)
    codes = {c["id"] for c in client.get("/api/complaints/?page_size=100").json()["results"]}
    expected = set(Complaint.objects.filter(ward_id=1).values_list("code", flat=True))
    assert codes == expected and expected
    other = Complaint.objects.exclude(ward_id=1).first()
    assert client.get(f"/api/complaints/{other.code}/").status_code == 404
    assert client.post(f"/api/complaints/{other.code}/assign/", {"staff": "x"}, format="json").status_code == 404
    points = client.get("/api/complaints/points/").json()
    ward_col = points["fields"].index("ward")
    assert points["count"] == len(expected) and all(r[ward_col] == 1 for r in points["rows"])
    settings.OFFICER_WARD_SCOPING = False
    assert len(client.get("/api/complaints/?page_size=100").json()["results"]) == Complaint.objects.count()
