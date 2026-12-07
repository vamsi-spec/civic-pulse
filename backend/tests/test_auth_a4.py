"""Auth plan A4: passkeys (WebAuthn) as the second step, recovery codes, a second step for every staff role after a
grace period, and two administrators for the riskiest administrator actions. A software authenticator stands in
for the phone, so the whole WebAuthn check runs (signature, challenge, origin, relying party)."""

import base64
import hashlib
import json
import os
from datetime import timedelta

import pytest
from apps.core.models import AuditLog
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import security as sec
from apps.accounts.models import AdminApproval, Passkey, User, UserSession
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db
cbor2 = pytest.importorskip("cbor2")  # installed with the webauthn package
pytest.importorskip("webauthn")
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class SoftAuthenticator:
    """A passkey in software: P-256 key, 'none' attestation, user present + verified."""

    def __init__(self, rp_id="localhost", origin="http://localhost:5173"):
        self.rp_id, self.origin = rp_id, origin
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(16)
        self.count = 0

    def _client_data(self, kind, challenge):
        return json.dumps({"type": kind, "challenge": challenge, "origin": self.origin, "crossOrigin": False}).encode()

    def create(self, options):
        nums = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")})
        auth_data = (hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x45]) + (0).to_bytes(4, "big")
                     + bytes(16) + len(self.cred_id).to_bytes(2, "big") + self.cred_id + cose)
        attestation = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {"id": b64(self.cred_id), "rawId": b64(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64(self._client_data("webauthn.create", options["challenge"])),
                             "attestationObject": b64(attestation), "transports": ["internal"]},
                "clientExtensionResults": {}, "authenticatorAttachment": "platform"}

    def get(self, options):
        self.count += 1
        client = self._client_data("webauthn.get", options["challenge"])
        auth_data = hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x05]) + self.count.to_bytes(4, "big")
        signature = self.key.sign(auth_data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(self.cred_id), "rawId": b64(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64(client), "authenticatorData": b64(auth_data),
                             "signature": b64(signature)},
                "clientExtensionResults": {}, "authenticatorAttachment": "platform"}


@pytest.fixture(autouse=True)
def _site(settings):
    settings.FRONTEND_URL = "http://localhost:5173"
    settings.WEBAUTHN_RP_ID, settings.WEBAUTHN_ORIGINS = "", []


def add_passkey(client, device, name="My phone"):
    options = client.post("/api/auth/passkeys/options/").json()
    assert options["rp"]["id"] == "localhost" and options["authenticatorSelection"]["userVerification"] == "required"
    res = client.post("/api/auth/passkeys/", {"credential": device.create(options), "name": name}, format="json")
    assert res.status_code == 201, res.content
    return res.json()


def password_step(client, user):
    res = client.post("/api/auth/login/", {"email": user.email, "password": PASSWORD}, format="json")
    assert res.status_code == 200 and res.json()["mfaRequired"], res.content
    return res.json()


def passkey_step(client, ticket, device):
    options = client.post("/api/auth/login/passkey/options/", {"mfaTicket": ticket}, format="json").json()
    return client.post("/api/auth/login/passkey/", {"mfaTicket": ticket, "credential": device.get(options)},
                       format="json")


# ------------------------------------------------------------------ passkeys
def test_add_a_passkey_and_sign_in_with_it(make_user, login):
    user = make_user("officer", email="pk1@test.in")
    phone = SoftAuthenticator()
    added = add_passkey(login(user), phone)
    assert added["name"] == "My phone" and Passkey.objects.filter(user=user).count() == 1

    browser = APIClient()
    first = password_step(browser, user)
    assert first["methods"] == ["passkey"] and "user" not in first  # not signed in yet
    res = passkey_step(browser, first["mfaTicket"], phone)
    assert res.status_code == 200, res.content
    assert UserSession.objects.filter(user=user, revoked_at__isnull=True, auth_level="two_step").exists()
    assert browser.get("/api/auth/me/").status_code == 200
    assert Passkey.objects.get(user=user).last_used_at is not None


def test_a_different_device_or_a_replayed_answer_is_refused(make_user, login):
    user = make_user("officer", email="pk2@test.in")
    phone = SoftAuthenticator()
    add_passkey(login(user), phone)
    browser = APIClient()

    ticket = password_step(browser, user)["mfaTicket"]
    options = browser.post("/api/auth/login/passkey/options/", {"mfaTicket": ticket}, format="json").json()
    thief = SoftAuthenticator()
    thief.cred_id = phone.cred_id  # same id, different key: the signature cannot match
    bad = browser.post("/api/auth/login/passkey/", {"mfaTicket": ticket, "credential": thief.get(options)},
                       format="json")
    assert bad.status_code == 400

    answer = phone.get(browser.post("/api/auth/login/passkey/options/", {"mfaTicket": ticket}, format="json").json())
    assert browser.post("/api/auth/login/passkey/", {"mfaTicket": ticket, "credential": answer},
                        format="json").status_code == 200
    again = APIClient().post("/api/auth/login/passkey/", {"mfaTicket": ticket, "credential": answer}, format="json")
    assert again.status_code == 400  # the challenge was used up


def test_a_passkey_made_for_another_site_does_not_work(make_user, login):
    user = make_user("officer", email="pk3@test.in")
    client = login(user)
    phishing = SoftAuthenticator(origin="https://civicpu1se.example.com")
    options = client.post("/api/auth/passkeys/options/").json()
    res = client.post("/api/auth/passkeys/", {"credential": phishing.create(options)}, format="json")
    assert res.status_code == 400 and not Passkey.objects.filter(user=user).exists()


def test_cannot_remove_the_last_second_step_of_a_role_that_needs_one(make_user, login, settings):
    settings.MFA_REQUIRED_ROLES = ("officer",)
    user = make_user("officer", email="pk4@test.in")
    client = login(user)
    p = add_passkey(client, SoftAuthenticator())
    assert client.delete(f"/api/auth/passkeys/{p['id']}/").status_code == 400
    second = add_passkey(client, SoftAuthenticator(), "Laptop")
    assert client.delete(f"/api/auth/passkeys/{second['id']}/").status_code == 204


# ------------------------------------------------------------------ recovery codes
def test_recovery_codes(make_user, login, world):
    user = make_user("reviewer", email="rc1@test.in")
    client = login(user)
    assert client.post("/api/auth/recovery-codes/").status_code == 400  # needs a second step first
    add_passkey(client, SoftAuthenticator())
    codes = client.post("/api/auth/recovery-codes/").json()["codes"]
    assert len(codes) == 10 and len(set(codes)) == 10 and all(len(c) == 11 for c in codes)

    lost_phone = APIClient()
    ticket = password_step(lost_phone, user)["mfaTicket"]
    res = lost_phone.post("/api/auth/login/mfa/", {"mfaTicket": ticket, "recoveryCode": codes[0].lower()},
                          format="json")
    assert res.status_code == 200 and res.json()["recoveryCodeUsed"] and res.json()["recoveryCodesLeft"] == 9
    assert client.get("/api/auth/me/").status_code == 401  # every other session ended
    assert AuditLog.objects.filter(actor=user, details__contains="recovery code").exists()
    from apps.notifications.models import Notification

    assert Notification.objects.filter(user=world["admin"], title="Recovery code used").exists()

    ticket = password_step(APIClient(), user)["mfaTicket"]
    reused = APIClient().post("/api/auth/login/mfa/", {"mfaTicket": ticket, "recoveryCode": codes[0]},
                              format="json")
    assert reused.status_code == 400  # each code works once


def test_new_codes_replace_the_old_ones(make_user, login):
    user = make_user("reviewer", email="rc2@test.in")
    client = login(user)
    add_passkey(client, SoftAuthenticator())
    old = client.post("/api/auth/recovery-codes/").json()["codes"]
    client.post("/api/auth/recovery-codes/")
    assert not sec.use_recovery_code(user, old[0])


# ------------------------------------------------------------------ every staff role, with a grace period
def test_grace_period_then_only_account_pages(make_user, login, settings):
    settings.MFA_REQUIRED_ROLES = ("officer",)
    settings.MFA_GRACE_DAYS = {"officer": 7}
    settings.MFA_POLICY_START = timezone.localdate().isoformat()
    user = make_user("officer", email="gr1@test.in")
    client = login(user)
    me = client.get("/api/auth/me/").json()
    assert me["mfaDueBy"] and me["mfaSetupRequired"] is False  # a banner, not a block
    assert client.get("/api/complaints/").status_code == 200

    settings.MFA_POLICY_START = (timezone.localdate() - timedelta(days=10)).isoformat()
    user.date_joined = timezone.now() - timedelta(days=10)
    user.save()
    blocked = client.get("/api/complaints/")
    assert blocked.status_code == 403 and blocked.json()["code"] == "mfa_setup_required"
    add_passkey(client, SoftAuthenticator())  # account pages still work, so the passkey can be added
    assert client.get("/api/complaints/").status_code == 200
    assert client.get("/api/auth/me/").json()["mfaDueBy"] is None


# ------------------------------------------------------------------ two administrators
def test_resetting_the_commissioners_second_step_needs_a_second_admin(world, make_user, login, settings):
    settings.ADMIN_FOUR_EYES = True
    boss = make_user("commissioner", email="boss2@test.in", staff_code="U901")
    add_passkey(login(boss), SoftAuthenticator())
    second_admin = make_user("admin", email="admin2@test.in", staff_code="U902")
    first = login(world["admin"])

    asked = first.post("/api/users/U901/reset-mfa/")
    assert asked.status_code == 202 and Passkey.objects.filter(user=boss).exists()
    approval_id = asked.json()["pendingApproval"]
    assert first.post(f"/api/users/approvals/{approval_id}/", {"approve": True}, format="json").status_code == 403
    waiting = login(second_admin).get("/api/users/approvals/").json()
    assert [w["id"] for w in waiting] == [approval_id] and waiting[0]["canDecide"]
    ok = login(second_admin).post(f"/api/users/approvals/{approval_id}/", {"approve": True}, format="json")
    assert ok.status_code == 200
    assert not Passkey.objects.filter(user=boss).exists()


def test_making_someone_an_administrator_needs_a_second_admin(world, make_user, login, settings):
    settings.ADMIN_FOUR_EYES = True
    officer = make_user("officer", email="up@test.in", staff_code="U903")
    second_admin = make_user("admin", email="admin3@test.in", staff_code="U904")
    first = login(world["admin"])
    res = first.patch("/api/users/U903/", {"role": "admin", "name": "R. Promoted"}, format="json")
    assert res.status_code == 202
    officer.refresh_from_db()
    assert officer.role == "officer" and officer.full_name == "R. Promoted"  # other changes apply at once
    created = first.post("/api/users/", {"name": "New Admin", "email": "na@test.in", "role": "admin"}, format="json")
    assert created.status_code == 400
    approval = AdminApproval.objects.get(target=officer)
    login(second_admin).post(f"/api/users/approvals/{approval.id}/", {"approve": True}, format="json")
    officer.refresh_from_db()
    assert officer.role == User.Role.ADMIN


def test_without_four_eyes_one_admin_is_enough(world, make_user, login, settings):
    settings.ADMIN_FOUR_EYES = False
    boss = make_user("commissioner", email="boss3@test.in", staff_code="U905")
    add_passkey(login(boss), SoftAuthenticator())
    assert login(world["admin"]).post("/api/users/U905/reset-mfa/").status_code == 200
    assert not Passkey.objects.filter(user=boss).exists()


def test_recovery_codes_survive_a_secret_key_rotation(make_user, settings):
    """docs/runbooks/rotate-secrets.md: the old key stays in DJANGO_SECRET_KEY_FALLBACKS for 30 days."""
    user = make_user("officer")
    settings.SECRET_KEY = "old-key-" + "x" * 50
    codes = sec.new_recovery_codes(user)
    settings.SECRET_KEY, settings.SECRET_KEY_FALLBACKS = "new-key-" + "y" * 50, []
    assert not sec.use_recovery_code(user, codes[0])  # without the fallback the printed codes would be dead
    settings.SECRET_KEY_FALLBACKS = ["old-key-" + "x" * 50]
    assert sec.use_recovery_code(user, codes[0])
    assert not sec.use_recovery_code(user, codes[0])  # still once only
