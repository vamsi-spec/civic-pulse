"""Auth plan A6: breached-password check (online with k-anonymity, offline file), unused staff accounts switched off
after a warning, old sessions tidied, the monthly access review, and the break-glass emergency account."""

import io
import re
from datetime import timedelta

import pytest
from apps.core.models import AuditLog
from apps.notifications.models import Message, Notification
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import breached, lifecycle
from apps.accounts.models import User, UserSession
from apps.core.tasks import JOB_NAMES
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db
STRONG = "Monsoon-Drains-2026!"
LEAKED = "Password@12345"


@pytest.fixture
def leaked_file(tmp_path, settings):
    words = tmp_path / "words.txt"
    words.write_text(f"123456\n{LEAKED}\nqwerty\n{PASSWORD}\n")
    out = tmp_path / "breached.txt"
    call_command("build_breached_list", str(words), out=str(out), stdout=io.StringIO())
    settings.BREACHED_PASSWORDS_FILE = str(out)
    return out


# ------------------------------------------------------------------ breached passwords
def test_offline_list_refuses_leaked_passwords(leaked_file, settings, make_user, login):
    settings.BREACHED_PASSWORD_CHECK = "offline"
    assert leaked_file.read_text().splitlines() == sorted(leaked_file.read_text().splitlines())
    client = login(make_user("field", email="bp1@test.in"))
    bad = client.post("/api/auth/password/change/", {"current": PASSWORD, "new": LEAKED}, format="json")
    assert bad.status_code == 400 and "data breaches" in bad.json()["new"][0]
    ok = client.post("/api/auth/password/change/", {"current": PASSWORD, "new": STRONG}, format="json")
    assert ok.status_code == 200


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_online_check_sends_only_five_characters(monkeypatch, settings):
    settings.BREACHED_PASSWORD_CHECK = "online"
    digest = breached.sha1(LEAKED)
    asked = []

    def fake_urlopen(request, timeout):
        asked.append(request.full_url)
        body = f"0000000000000000000000000000000000A:0\r\n{digest[5:]}:4821\r\n"
        return FakeResponse(body.encode())

    monkeypatch.setattr(breached.urllib.request, "urlopen", fake_urlopen)
    assert breached.times_breached(LEAKED) == 4821
    assert asked == [f"https://api.pwnedpasswords.com/range/{digest[:5]}"]  # never the password or full hash
    assert breached.times_breached(STRONG) == 0


def test_no_network_falls_back_to_the_file_or_lets_it_pass(monkeypatch, settings, leaked_file):
    def down(request, timeout):
        raise OSError("no route")

    monkeypatch.setattr(breached.urllib.request, "urlopen", down)
    settings.BREACHED_PASSWORD_CHECK = "both"
    assert breached.times_breached(LEAKED) == 1
    settings.BREACHED_PASSWORD_CHECK = "online"
    assert breached.times_breached(LEAKED) is None  # unknown: the password is accepted, the failure is logged


def test_an_old_password_found_in_a_breach_must_be_changed(leaked_file, settings, make_user):
    settings.BREACHED_PASSWORD_CHECK = "offline"
    user = make_user("officer", email="kumar@gvmc.gov.in")  # its password (PASSWORD) is in the list
    client = APIClient()
    assert client.post("/api/auth/login/", {"email": user.email, "password": PASSWORD},
                       format="json").status_code == 200
    user.refresh_from_db()
    assert user.must_change_password and user.password_checked_at
    assert Message.objects.filter(template="password_breached", to=user.email).exists()
    assert client.get("/api/complaints/").json()["code"] == "password_change_required"


# ------------------------------------------------------------------ unused accounts
def test_unused_staff_accounts_are_warned_then_switched_off(world, make_user, settings):
    now = timezone.now()
    old = make_user("field", email="gone@gvmc.gov.in", staff_code="U960", department=world["field"].department)
    old.last_login = now - timedelta(days=95)
    old.save()
    soon = make_user("reviewer", email="soon@gvmc.gov.in", staff_code="U961", department=world["field"].department)
    soon.last_login = now - timedelta(days=85)
    soon.save()
    citizen = world["citizen"]
    citizen.last_login = now - timedelta(days=400)
    citizen.save()
    UserSession.objects.create(key_hash="x" * 64, user=old, role_at_issue="field", auth_level="password",
                               created_at=now, last_seen_at=now, reauth_at=now,
                               idle_expires_at=now + timedelta(hours=1),
                               absolute_expires_at=now + timedelta(hours=8))

    result = lifecycle.daily(now)
    old.refresh_from_db()
    assert not old.is_active and result["deactivated"] >= 1
    assert UserSession.objects.get(user=old).revoked_reason == "account not used"
    assert AuditLog.objects.filter(action="User deactivated", entity_id="U960").exists()
    assert Notification.objects.filter(user=world["admin"], title="Unused accounts switched off").exists()
    assert Message.objects.filter(template="dormant_warning", to=soon.email).count() == 1
    lifecycle.daily(now)
    assert Message.objects.filter(template="dormant_warning", to=soon.email).count() == 1  # warned once
    citizen.refresh_from_db()
    assert citizen.is_active  # citizens are never switched off


def test_old_sessions_are_tidied(make_user):
    user = make_user("officer", email="old@test.in")
    then = timezone.now() - timedelta(days=200)
    UserSession.objects.create(key_hash="y" * 64, user=user, role_at_issue="officer", auth_level="password",
                               created_at=then, last_seen_at=then, reauth_at=then, idle_expires_at=then,
                               absolute_expires_at=then, revoked_at=then, revoked_reason="signed out")
    assert lifecycle.daily()["sessionsDeleted"] == 1


def test_lifecycle_jobs_are_scheduled(settings):
    assert {"accounts", "access_review"} <= set(JOB_NAMES)
    if settings.CELERY_BEAT_SCHEDULE:
        assert {"accounts", "access_review"} <= set(settings.CELERY_BEAT_SCHEDULE)


# ------------------------------------------------------------------ access review
def test_access_review_download(world, login):
    from openpyxl import load_workbook

    res = login(world["admin"]).get("/api/users/access-review/")
    assert res.status_code == 200 and "spreadsheetml" in res["Content-Type"]
    rows = list(load_workbook(io.BytesIO(res.content)).active.iter_rows(values_only=True))
    assert rows[3][0] == "Staff code"
    assert any(r[2] == world["officer"].email for r in rows[4:])
    assert all(r[2] != world["citizen"].email for r in rows[4:])  # staff only
    assert login(world["officer"]).get("/api/users/access-review/").status_code == 403


# ------------------------------------------------------------------ break-glass
def test_break_glass_account_raises_the_alarm(world, settings):
    out = io.StringIO()
    call_command("create_break_glass", email="emergency@gvmc.gov.in", stdout=out)
    password = re.search(r"Password:\s+(\S+)", out.getvalue()).group(1)
    user = User.objects.get(email="emergency@gvmc.gov.in")
    assert user.is_break_glass and user.role == "admin" and user.totp_enabled
    assert user.recovery_codes.filter(used_at__isnull=True).count() == 10

    res = APIClient().post("/api/auth/login/", {"email": user.email, "password": password}, format="json")
    assert res.status_code == 200 and res.json()["mfaRequired"]  # still needs its second step
    assert AuditLog.objects.filter(action="Break-glass account used").exists()
    assert Notification.objects.filter(user=world["admin"], title="Emergency administrator account used").exists()

    user.last_login = timezone.now() - timedelta(days=400)
    user.save()
    lifecycle.daily()
    user.refresh_from_db()
    assert user.is_active  # never switched off for being unused


def test_break_glass_cannot_take_over_an_ordinary_account(world):
    with pytest.raises(SystemExit):
        call_command("create_break_glass", email=world["admin"].email, stdout=io.StringIO())
