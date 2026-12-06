"""Auth plan A1: no account discovery by timing, authenticator codes work once, a safer refresh endpoint,
Argon2id hashing, 12-character minimum."""

import time
from datetime import timedelta

import pytest
from apps.core.models import AuditLog
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken, UntypedToken

from apps.accounts import auth_views
from apps.accounts import security as sec
from apps.accounts.models import User
from tests.conftest import PASSWORD


@pytest.fixture
def api(token_api):
    """These tests check token behaviour (machine clients): no cookie session, tokens in the sign-in answer."""
    return token_api

pytestmark = pytest.mark.django_db
STRONG = "Monsoon-Drains-2026!"


def sign_in(api, email, password=PASSWORD):
    return api.post("/api/auth/login/", {"email": email, "password": password}, format="json")


def refresh(api, token):
    return api.post("/api/auth/refresh/", {"refresh": token}, format="json")


def with_mfa(make_user, login, email="mfa1@test.in"):
    user = make_user("officer", email=email)
    client = login(user)
    secret = client.get("/api/auth/mfa/").json()["secret"]
    code = sec.totp_now(secret)
    assert client.post("/api/auth/mfa/", {"code": code}, format="json").status_code == 200
    user.refresh_from_db()
    return user, secret, code


# ------------------------------------------------------------------ G5: unknown emails cost the same time
def test_unknown_or_inactive_email_still_hashes_the_password(api, make_user, monkeypatch):
    calls = []
    monkeypatch.setattr(sec, "spend_password_time", lambda pw: calls.append(pw))
    assert sign_in(api, "nobody@test.in", "whatever-123").status_code == 401
    make_user("officer", email="gone@test.in", is_active=False)
    assert sign_in(api, "gone@test.in").status_code == 401
    assert calls == ["whatever-123", PASSWORD]
    assert sign_in(api, "nobody@test.in").json() == sign_in(api, "gone@test.in").json()  # same message


# ------------------------------------------------------------------ G3: an authenticator code works once
def test_same_code_cannot_be_used_twice(api, make_user, login):
    user, secret, used_at_setup = with_mfa(make_user, login)
    ticket = sign_in(api, user.email).json()["mfaTicket"]
    again = api.post("/api/auth/login/mfa/", {"mfaTicket": ticket, "code": used_at_setup}, format="json")
    assert again.status_code == 400  # the code that switched two-step on is spent

    nxt = sec.totp_now(secret, time.time() + 30)  # the next 30-second code (accepted for clock drift)
    ok = api.post("/api/auth/login/mfa/", {"mfaTicket": ticket, "code": nxt}, format="json")
    assert ok.status_code == 200 and ok.json()["access"]
    ticket2 = sign_in(api, user.email).json()["mfaTicket"]
    replay = api.post("/api/auth/login/mfa/", {"mfaTicket": ticket2, "code": nxt}, format="json")
    assert replay.status_code == 400


def test_totp_accept_refuses_older_steps(make_user, login):
    user, secret, _ = with_mfa(make_user, login, "mfa2@test.in")
    now = (user.totp_last_step + 1) * sec.STEP_S + 1  # inside the step after the one used at setup
    assert sec.totp_accept(user, sec.totp_now(secret, now), at=now)
    assert not sec.totp_accept(user, sec.totp_now(secret, now), at=now)          # same step
    assert not sec.totp_accept(user, sec.totp_now(secret, now - 30), at=now)     # an earlier step
    stale = User.objects.get(pk=user.pk)
    stale.totp_last_step = 0  # another request that read the row before the update
    assert not sec.totp_accept(stale, sec.totp_now(secret, now), at=now)


# ------------------------------------------------------------------ G8: refresh
def test_refresh_rotates_and_the_new_token_works(api, make_user):
    user = make_user("reviewer", email="r1@test.in")
    a = sign_in(api, user.email).json()
    b = refresh(api, a["refresh"]).json()
    assert b["access"] and b["refresh"] != a["refresh"]
    assert refresh(api, b["refresh"]).status_code == 200


def test_second_tab_at_the_same_moment_is_not_an_attack(api, make_user):
    user = make_user("reviewer", email="r2@test.in")
    a = sign_in(api, user.email).json()
    b = refresh(api, a["refresh"]).json()
    assert refresh(api, a["refresh"]).status_code == 401  # spent, within the grace period
    assert refresh(api, b["refresh"]).status_code == 200  # the other tab's session is untouched
    assert not AuditLog.objects.filter(action="Possible stolen session").exists()


def test_reused_refresh_token_ends_every_session(api, make_user):
    user = make_user("officer", email="r3@test.in")
    a = sign_in(api, user.email).json()
    b = refresh(api, a["refresh"]).json()
    jti = UntypedToken(a["refresh"])["jti"]
    cache.set(auth_views.ROTATED_KEY.format(jti), timezone.now().timestamp() - 120, 3600)  # swapped 2 min ago
    time.sleep(1.1)  # token times have whole seconds
    assert refresh(api, a["refresh"]).status_code == 401  # the thief (or the owner) comes back with the old token
    assert refresh(api, b["refresh"]).status_code == 401  # ... and the other copy is dead too
    api.credentials(HTTP_AUTHORIZATION="Bearer " + b["access"])
    assert api.get("/api/auth/me/").status_code == 401
    assert AuditLog.objects.filter(action="Possible stolen session", actor=user).exists()


def test_refresh_refused_after_deactivation_or_password_change(api, make_user):
    user = make_user("field", email="r4@test.in")
    a = sign_in(api, user.email).json()
    user.is_active = False
    user.save()
    assert refresh(api, a["refresh"]).status_code == 401

    user.is_active = True
    user.save()
    b = sign_in(api, user.email).json()
    time.sleep(1.1)
    user.tokens_valid_after = timezone.now()  # what a password change does
    user.save()
    assert refresh(api, b["refresh"]).status_code == 401


def test_refresh_stops_at_the_absolute_limit(api, make_user, settings):
    settings.REFRESH_ABSOLUTE_DAYS = 30
    user = make_user("officer", email="r5@test.in")
    token = RefreshToken.for_user(user)
    token["auth_time"] = int((timezone.now() - timedelta(days=31)).timestamp())
    res = refresh(api, str(token))
    assert res.status_code == 401 and res.json()["code"] == "session_too_old"


def test_admin_refresh_outside_allowed_networks(api, world, settings):
    a = sign_in(api, world["admin"].email).json()
    settings.ADMIN_ALLOWED_NETWORKS = ("10.0.0.0/8",)
    res = api.post("/api/auth/refresh/", {"refresh": a["refresh"]}, format="json", HTTP_X_REAL_IP="203.0.113.9")
    assert res.status_code == 403 and res.json()["code"] == "admin_network"


# ------------------------------------------------------------------ G11: Argon2id, 12 characters
def test_new_passwords_use_argon2_and_old_hashes_are_upgraded(api, make_user):
    pytest.importorskip("argon2")
    user = make_user("reviewer", email="h1@test.in")
    assert user.password.startswith("argon2$")
    user.password = make_password(PASSWORD, hasher="pbkdf2_sha256")
    user.save()
    assert sign_in(api, user.email).status_code == 200
    user.refresh_from_db()
    assert user.password.startswith("argon2$")


def test_password_length_rules(api, make_user, login):
    user = make_user("field", email="len@test.in")
    client = login(user)
    short = client.post("/api/auth/password/change/", {"current": PASSWORD, "new": "Rain-Drain1"}, format="json")
    assert short.status_code == 400  # 11 characters
    huge = client.post("/api/auth/password/change/", {"current": PASSWORD, "new": "w" * 60 + "-Drain-" * 10},
                       format="json")
    assert huge.status_code == 400  # over 128
    assert client.post("/api/auth/password/change/", {"current": PASSWORD, "new": STRONG},
                       format="json").status_code == 200
