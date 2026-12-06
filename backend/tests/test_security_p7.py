"""
Security hardening (production phase P7): tamper-evident audit log, virus scanning of uploads, administrator
network allowlist, and the client address Django trusts.
"""

import io
import socket
import threading

import pytest
from apps.complaints.images import PhotoError, process_photo
from apps.core.audit import client_ip, record
from apps.core.models import AuditLog
from apps.notifications.models import Notification
from django.core.management import call_command
from django.test import RequestFactory

from apps.core import audit_chain

from .conftest import PASSWORD, png_bytes


def write_entries(n=5):
    req = RequestFactory().get("/")
    req.user = type("Anon", (), {"is_authenticated": False})()
    for i in range(n):
        record(req, "Test action", "Complaint", f"CP-AP-{i:05d}", f"entry {i}")


# ------------------------------------------------------------------ audit log
def test_new_entries_form_a_chain(db):
    write_entries(5)
    rows = list(AuditLog.objects.order_by("id"))
    assert all(len(r.hash) == 64 for r in rows)
    assert [r.prev_hash for r in rows[1:]] == [r.hash for r in rows[:-1]]
    report = audit_chain.verify()
    assert report["ok"] and report["checked"] == 5 and report["head"] == rows[-1].hash


def test_editing_an_entry_is_detected(db):
    write_entries(5)
    victim = AuditLog.objects.order_by("id")[2]
    AuditLog.objects.filter(pk=victim.pk).update(details="nothing happened here")  # behind the app's back
    report = audit_chain.verify()
    assert not report["ok"] and any("content was changed" in p for p in report["problems"])


def test_deleting_an_entry_is_detected(db):
    write_entries(5)
    AuditLog.objects.filter(pk=AuditLog.objects.order_by("id")[2].pk).delete()
    report = audit_chain.verify()
    assert not report["ok"] and any("does not follow" in p for p in report["problems"])


def test_the_app_cannot_change_an_entry(db):
    write_entries(1)
    row = AuditLog.objects.get()
    row.details = "changed"
    with pytest.raises(ValueError):
        row.save()


def test_older_unhashed_rows_are_reported_not_flagged(db):
    from django.utils import timezone

    AuditLog.objects.bulk_create([AuditLog(at=timezone.now(), actor_name="seed", action="Seeded", entity="X",
                                           entity_id="1")])  # like seed_demo: before the chain
    write_entries(2)
    report = audit_chain.verify()
    assert report["ok"] and report["unhashedBeforeChain"] == 1 and report["checked"] == 2


def test_nightly_check_alerts_administrators(world):
    write_entries(3)
    AuditLog.objects.filter(pk=AuditLog.objects.order_by("id")[1].pk).update(action="Edited")
    result = audit_chain.nightly_check()
    assert result["ok"] is False and result["problems"] >= 1
    assert Notification.objects.filter(user=world["admin"], kind="security").exists()
    assert not Notification.objects.filter(user=world["officer"], kind="security").exists()


def test_verify_command_exit_code(db):
    write_entries(2)
    call_command("verify_audit_log")  # intact: no exit
    AuditLog.objects.filter(pk=AuditLog.objects.order_by("id")[0].pk).update(entity_id="X")
    with pytest.raises(SystemExit) as exc:
        call_command("verify_audit_log")
    assert exc.value.code == 1


# ------------------------------------------------------------------ virus scan
class FakeClamd:
    """A tiny clamd: answers INSTREAM with OK, or FOUND when the data contains the EICAR test string."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                data = b""
                while not data.endswith(b"\0\0\0\0"):
                    got = conn.recv(65536)
                    if not got:
                        break
                    data += got
                found = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE" in data
                conn.sendall(b"stream: Eicar-Test-Signature FOUND\0" if found else b"stream: OK\0")

    def close(self):
        self.sock.close()


@pytest.fixture
def clamd(settings):
    server = FakeClamd()
    settings.CLAMAV_HOST, settings.CLAMAV_PORT, settings.CLAMAV_REQUIRED = "127.0.0.1", server.port, True
    yield server
    server.close()


EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


def upload(data, name):
    f = io.BytesIO(data)
    f.name, f.size = name, len(data)
    return f


def test_clean_photo_passes_the_scan(clamd):
    data = png_bytes((400, 300)).getvalue()
    photo, _ = process_photo(upload(data, "ok.png"))
    assert photo.size > 0


def test_infected_upload_is_rejected(clamd):
    with pytest.raises(PhotoError, match="virus scanner"):
        process_photo(upload(png_bytes((400, 300)).getvalue() + EICAR, "bad.png"))


def test_infected_csv_import_is_rejected(clamd, world, login):
    csv_file = io.BytesIO(b"category,description,lat,lng\n" + EICAR)
    csv_file.name = "complaints.csv"
    res = login(world["admin"]).post("/api/imports/", {"file": csv_file}, format="multipart")
    assert res.status_code == 400 and "virus scanner" in res.json()["detail"]


def test_scanner_down_blocks_uploads_only_when_required(settings):
    settings.CLAMAV_HOST, settings.CLAMAV_PORT = "127.0.0.1", 1  # nothing listens there
    settings.CLAMAV_REQUIRED = True
    with pytest.raises(PhotoError, match="could not be checked"):
        process_photo(upload(png_bytes((200, 200)).getvalue(), "a.png"))
    settings.CLAMAV_REQUIRED = False
    assert process_photo(upload(png_bytes((200, 200)).getvalue(), "a.png"))[0].size > 0


# ------------------------------------------------------------------ administrator network allowlist
def test_admin_sign_in_only_from_allowed_networks(world, api, settings):
    settings.ADMIN_ALLOWED_NETWORKS = ("10.0.0.0/8",)
    body = {"email": world["admin"].email, "password": PASSWORD}
    outside = api.post("/api/auth/login/", body, format="json", HTTP_X_REAL_IP="203.0.113.9")
    assert outside.status_code == 403 and outside.json()["code"] == "admin_network"
    assert AuditLog.objects.filter(action="Sign-in refused").exists()
    inside = api.post("/api/auth/login/", body, format="json", HTTP_X_REAL_IP="10.1.2.3")
    assert inside.status_code == 200
    # a session (cookie) taken home stops working outside the office network
    assert api.get("/api/users/", HTTP_X_REAL_IP="203.0.113.9").status_code == 403
    assert api.get("/api/users/", HTTP_X_REAL_IP="10.1.2.3").status_code == 200


def test_other_roles_are_not_restricted(world, api, settings):
    settings.ADMIN_ALLOWED_NETWORKS = ("10.0.0.0/8",)
    res = api.post("/api/auth/login/", {"email": world["officer"].email, "password": PASSWORD}, format="json",
                   HTTP_X_REAL_IP="203.0.113.9")
    assert res.status_code == 200


def test_django_admin_site_is_blocked_outside(db, client, settings):
    settings.ADMIN_ALLOWED_NETWORKS = ("10.0.0.0/8",)
    assert client.get("/admin/login/", HTTP_X_REAL_IP="203.0.113.9").status_code == 403
    assert client.get("/admin/login/", HTTP_X_REAL_IP="10.9.9.9").status_code == 200


def test_the_address_nginx_saw_wins_over_a_forged_header():
    req = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 10.0.0.5", HTTP_X_REAL_IP="198.51.100.7")
    assert client_ip(req) == "198.51.100.7"
    assert client_ip(RequestFactory().get("/", HTTP_X_FORWARDED_FOR="1.2.3.4")) == "1.2.3.4"  # no proxy (dev)
