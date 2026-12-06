"""
Tamper-evident audit log (production phase P7, OWASP ASVS 7.3).

Every new AuditLog row stores the SHA-256 of its own content together with the previous row's hash, so the rows form
a chain: changing, deleting or inserting a row anywhere breaks every hash after it. verify() walks the chain; the
nightly job also writes the newest hash to the server log ("anchor"), which is kept for 180 days elsewhere (P8),
so even a complete rewrite of the chain would not match the anchors.

The chain starts at the first hashed row. Rows written before phase P7 (or by seed_demo) carry no hash and are
reported, not counted as tampering, as long as they all come before the chain starts.
"""

import hashlib
import json
import logging
from datetime import UTC

from django.db import connection, transaction

log = logging.getLogger("civicpulse.audit")
LOCK_ID = 7_310_201  # pg_advisory_xact_lock key: one writer at a time extends the chain


def content(row):
    return json.dumps([
        row.at.astimezone(UTC).isoformat() if row.at else "",  # the database returns UTC: hash it the same way
        row.actor_name, row.role, row.action, row.entity, str(row.entity_id),
        row.details, str(row.ip or ""), row.code or "",
    ], ensure_ascii=False, separators=(",", ":"))


def digest(prev_hash, row):
    return hashlib.sha256(f"{prev_hash}|{content(row)}".encode()).hexdigest()


def link(row):
    """Fill row.prev_hash and row.hash just before it is inserted (called from AuditLog.save)."""
    from .models import AuditLog

    with transaction.atomic():
        if connection.vendor == "postgresql":
            with connection.cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(%s)", [LOCK_ID])
        prev = AuditLog.objects.exclude(hash="").order_by("-id").values_list("hash", flat=True).first() or ""
        row.prev_hash = prev
        row.hash = digest(prev, row)
        return prev


def verify():
    """Walk the chain in insertion order. Returns a report dict; ok is False when anything was changed."""
    from .models import AuditLog

    problems, unhashed_before, checked, prev, started = [], 0, 0, "", False
    for row in AuditLog.objects.order_by("id").iterator(chunk_size=2000):
        if not row.hash:
            if started:
                problems.append(f"row {row.id}: no hash inside the chain (row inserted without the app?)")
            else:
                unhashed_before += 1
            continue
        if not started:
            started, prev = True, row.prev_hash  # the first link may point at a row that was purged with the demo data
        if row.prev_hash != prev:
            problems.append(f"row {row.id}: does not follow the previous row (a row was deleted or inserted)")
        if digest(row.prev_hash, row) != row.hash:
            problems.append(f"row {row.id}: content was changed after it was written")
        prev = row.hash
        checked += 1
        if len(problems) >= 50:
            problems.append("… stopped after 50 problems")
            break
    return {"ok": not problems, "checked": checked, "unhashedBeforeChain": unhashed_before, "problems": problems,
            "head": prev}


def nightly_check():
    """Verify the chain, log the newest hash as an anchor, and tell administrators if the chain is broken."""
    report = verify()
    log.info("audit anchor: head=%s rows=%s ok=%s", report["head"], report["checked"], report["ok"])
    if not report["ok"]:
        from apps.accounts.models import User
        from apps.notifications.services import notify

        log.error("AUDIT LOG CHAIN BROKEN: %s", report["problems"][:5])
        notify(User.objects.filter(role=User.Role.ADMIN, is_active=True), "security",
               "Audit log integrity check failed", "; ".join(report["problems"][:3]))
    return {k: report[k] for k in ("ok", "checked", "unhashedBeforeChain", "head")} | {
        "problems": len(report["problems"])}
