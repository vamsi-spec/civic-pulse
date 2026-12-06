"""Auth plan A2: the website signs in with an HttpOnly cookie session (no tokens in the browser), CSRF on every
change, timeouts per role, sessions ended by sign-out, password change, role change and deactivation."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import sessions
from apps.accounts.models import UserSession
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db
STRONG = "Monsoon-Drains-2026!"
COOKIE = "cp_session"  # plain-HTTP name in tests (HTTPS uses __Host-cp_session)


def sign_in(client, user, password=PASSWORD):
    return client.post("/api/auth/login/", {"email": user.email, "password": password}, format="json")


def only_session(user):
    return UserSession.objects.get(user=user, revoked_at__isnull=True)


# ------------------------------------------------------------------ the cookie
def test_sign_in_sets_an_httponly_cookie_and_no_tokens(api, make_user):
    user = make_user("officer", email="c1@test.in")
    res = sign_in(api, user)
    assert res.status_code == 200
    body = res.json()
    assert "access" not in body and "refresh" not in body  # nothing a page script could steal
    assert body["user"]["email"] == user.email and body["session"]["idleMinutes"] == 30
    cookie = res.cookies[COOKIE]
    assert cookie["httponly"] and cookie["samesite"] == "Lax" and cookie["path"] == "/"
    assert api.get("/api/auth/me/").status_code == 200  # the cookie alone signs the browser in
    assert UserSession.objects.get(user=user).key_hash != cookie.value  # only the hash is stored


def test_secure_cookie_names_over_https(settings):
    settings.AUTH_COOKIE_SECURE = True
    assert sessions.cookie_name() == "__Host-cp_session"


def test_session_endpoint_for_visitors_and_users(api, make_user):
    anon = api.get("/api/auth/session/")
    assert anon.status_code == 200 and anon.json() == {"user": None, "session": None}
    assert "csrftoken" in anon.cookies  # the website needs it before signing in
    user = make_user("reviewer", email="c2@test.in")
    sign_in(api, user)
    res = api.get("/api/auth/session/")
    assert res.json()["user"]["email"] == user.email and res["X-Session-Expires"]
    assert res["Cache-Control"] == "no-store"


def test_each_sign_in_is_a_new_session(api, make_user):
    user = make_user("officer", email="c3@test.in")
    first = sign_in(api, user).cookies[COOKIE].value
    second = sign_in(api, user).cookies[COOKIE].value
    assert first != second
    assert UserSession.objects.filter(user=user, revoked_at__isnull=True).count() == 1  # the first one ended


def test_bearer_tokens_can_be_switched_off(token_api, make_user, settings):
    user = make_user("officer", email="c4@test.in")
    access = sign_in(token_api, user).json()["access"]
    assert token_api.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access}").status_code == 200
    settings.AUTH_ACCEPT_BEARER = False
    assert token_api.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access}").status_code == 401


# ------------------------------------------------------------------ CSRF
def test_changes_need_the_csrf_token(make_user):
    user = make_user("officer", email="c5@test.in")
    browser = APIClient(enforce_csrf_checks=True)
    assert sign_in(browser, user).status_code == 403  # sign-in too (login CSRF)
    token = browser.get("/api/auth/session/").cookies["csrftoken"].value
    assert browser.post("/api/auth/login/", {"email": user.email, "password": PASSWORD}, format="json",
                        HTTP_X_CSRFTOKEN=token).status_code == 200
    token = browser.cookies["csrftoken"].value  # rotated at sign-in
    assert browser.get("/api/auth/me/").status_code == 200  # reading needs no token
    no_token = browser.patch("/api/auth/me/", {"language": "te"}, format="json")
    assert no_token.status_code == 403 and "CSRF" in no_token.json()["detail"]
    ok = browser.patch("/api/auth/me/", {"language": "te"}, format="json", HTTP_X_CSRFTOKEN=token)
    assert ok.status_code == 200


# ------------------------------------------------------------------ time limits
def test_role_time_limits(api, make_user, world):
    sign_in(api, world["admin"])
    s = only_session(world["admin"])
    assert s.idle_expires_at - s.created_at == timedelta(minutes=15)
    assert s.absolute_expires_at - s.created_at == timedelta(hours=8)
    citizen = APIClient()
    sign_in(citizen, make_user("field", email="c6@test.in"))
    f = UserSession.objects.get(user__email="c6@test.in")
    assert f.idle_expires_at - f.created_at == timedelta(hours=2)


def test_idle_session_ends(api, make_user):
    user = make_user("officer", email="c7@test.in")
    sign_in(api, user)
    UserSession.objects.filter(user=user).update(idle_expires_at=timezone.now() - timedelta(seconds=1))
    res = api.get("/api/auth/me/")
    assert res.status_code == 401
    assert UserSession.objects.get(user=user).revoked_reason == "inactive too long"
    assert res.cookies[COOKIE].value == ""  # the browser is told to forget the cookie


def test_absolute_limit_ends_even_an_active_session(api, make_user):
    user = make_user("officer", email="c8@test.in")
    sign_in(api, user)
    UserSession.objects.filter(user=user).update(absolute_expires_at=timezone.now() - timedelta(seconds=1))
    assert api.get("/api/auth/me/").status_code == 401


def test_activity_moves_the_idle_limit_but_background_checks_do_not(api, make_user):
    user = make_user("officer", email="c9@test.in")
    sign_in(api, user)
    past = timezone.now() - timedelta(minutes=5)
    UserSession.objects.filter(user=user).update(last_seen_at=past, idle_expires_at=past + timedelta(minutes=30))
    api.get("/api/notifications/", HTTP_X_CIVICPULSE_BACKGROUND="1")
    assert only_session(user).last_seen_at == past  # the bell checking for news is not activity
    api.get("/api/auth/me/")
    s = only_session(user)
    assert s.last_seen_at > past and s.idle_expires_at > timezone.now() + timedelta(minutes=29)


# ------------------------------------------------------------------ ending sessions
def test_sign_out_ends_the_session_and_the_old_cookie_is_useless(api, make_user):
    user = make_user("officer", email="d1@test.in")
    key = sign_in(api, user).cookies[COOKIE].value
    assert api.post("/api/auth/logout/", {}, format="json").status_code == 204
    thief = APIClient()
    thief.cookies[COOKIE] = key
    assert thief.get("/api/auth/me/").status_code == 401
    assert UserSession.objects.get(user=user).revoked_reason == "signed out"


def test_sign_out_everywhere(make_user):
    user = make_user("officer", email="d2@test.in")
    phone, laptop = APIClient(), APIClient()
    sign_in(phone, user)
    sign_in(laptop, user)
    assert laptop.post("/api/auth/logout-all/").status_code == 204
    assert phone.get("/api/auth/me/").status_code == 401
    assert laptop.get("/api/auth/me/").status_code == 401


def test_password_change_keeps_this_browser_and_ends_the_others(make_user):
    user = make_user("field", email="d3@test.in")
    phone, laptop = APIClient(), APIClient()
    sign_in(phone, user)
    sign_in(laptop, user)
    res = laptop.post("/api/auth/password/change/", {"current": PASSWORD, "new": STRONG}, format="json")
    assert res.status_code == 200 and "access" not in res.json()
    assert laptop.get("/api/auth/me/").status_code == 200
    assert phone.get("/api/auth/me/").status_code == 401


def test_role_change_and_deactivation_end_sessions(make_user):
    user = make_user("officer", email="d4@test.in")
    browser = APIClient()
    sign_in(browser, user)
    user.role = "reviewer"
    user.save()
    assert browser.get("/api/auth/me/").status_code == 401
    assert UserSession.objects.get(user=user).revoked_reason == "role changed"

    sign_in(browser, user)
    user.is_active = False
    user.save()
    assert browser.get("/api/auth/me/").status_code == 401


def test_citizen_sms_sign_in_gets_a_long_session(api, settings):
    settings.APP_MODE, settings.SMS_BACKEND = "demo", "console"
    code = api.post("/api/auth/otp/", {"phone": "98480 55667"}, format="json").json()["devCode"]
    res = api.post("/api/auth/otp/verify/", {"phone": "9848055667", "code": code}, format="json")
    assert res.status_code == 200 and res.json()["isNew"] is True and "access" not in res.json()
    s = UserSession.objects.get(user__phone="+919848055667")
    assert s.auth_level == "sms" and s.idle_expires_at - s.created_at == timedelta(days=30)
    assert api.get("/api/auth/me/").json()["role"] == "citizen"


def test_device_label():
    ua = ("Mozilla/5.0 (Linux; Android 14; SM-A145F) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/131.0.0.0 Mobile Safari/537.36")
    assert sessions.device_label(ua) == "Chrome on Android"
    assert sessions.device_label("") == "Browser on unknown system"
