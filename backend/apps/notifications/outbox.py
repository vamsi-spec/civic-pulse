"""
Outbox (phase P4): every SMS and email is first stored as a Message, then sent by the worker every minute.
A failed send is retried after 1, 5, 15 and 60 minutes, then marked failed for an admin to look at.
Each message has a unique event key, so one event never sends the same person two copies.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.core import clock

from . import channels, templates
from .models import Message, Notification, Preference

log = logging.getLogger("civicpulse.notifications")
BACKOFF_MIN = [1, 5, 15, 60]
MAX_ATTEMPTS = len(BACKOFF_MIN) + 1
# Staff get an email straight away for these; everything else waits for the daily digest.
EMAIL_KINDS = {"assigned", "escalation", "reopen", "transfer"}


def real_email(address):
    return bool(address) and not address.endswith(".invalid")  # citizens signed in by phone have no real email


def prefs_for(user_ids):
    found = {p.user_id: p for p in Preference.objects.filter(user_id__in=user_ids)}
    return {uid: found.get(uid) or Preference(user_id=uid) for uid in user_ids}


def track_link(code):
    return f"{settings.FRONTEND_URL.rstrip('/')}/app/track?id={code}"


def staff_link(code):
    return f"{settings.FRONTEND_URL.rstrip('/')}/app/complaints/{code}"


def _create(**fields):
    """Insert one outbox row; a repeat of the same event (same key) is ignored."""
    now = clock.now()
    try:
        with transaction.atomic():
            m = Message.objects.create(created_at=now, next_attempt_at=now, **fields)
    except IntegrityError:
        return None
    if settings.JOB_RUNNER == "celery":  # send within seconds, once the surrounding change is saved
        transaction.on_commit(lambda: _kick(m.id))
    return m


def _kick(message_id):
    try:
        from apps.core.tasks import deliver_message

        deliver_message.delay(message_id)
    except Exception:  # the queue is down: the minute-by-minute outbox job sends it instead
        log.warning("could not queue message %s for immediate sending", message_id)


def deliver_one(message_id):
    """Send one queued message now if it is due (used by the Celery task right after it is queued)."""
    now = clock.now()
    with transaction.atomic():
        m = (Message.objects.select_for_update(skip_locked=True)
             .filter(pk=message_id, status=Message.Status.QUEUED, next_attempt_at__lte=now).first())
        if m is None:
            return False  # already sent, or another worker has it
        return _attempt(m, now)


def queue_sms(*, to, template, values, language="en", user=None, complaint=None, event_key):
    text, variables, lang = templates.render(template, language, values)
    return _create(channel=Message.Channel.SMS, to=to, template=template, language=lang, body=text,
                   variables=variables, user=user, complaint=complaint, event_key=event_key[:120])


def queue_email(*, to, subject, body, template, user=None, complaint=None, event_key):
    return _create(channel=Message.Channel.EMAIL, to=to, template=template, subject=subject[:200], body=body,
                   user=user, complaint=complaint, event_key=event_key[:120])


def fan_out(notifications, users, kind, sms=None):
    """After in-app notifications are stored: queue SMS for citizens and email for staff, as they prefer."""
    by_id = {u.id: u for u in users}
    prefs = prefs_for(list(by_id))
    for n in notifications:
        u, p = by_id[n.user_id], prefs[n.user_id]
        code = n.complaint.code if n.complaint_id else ""
        if u.role == "citizen":
            if sms and u.phone and p.sms:
                template, values = sms
                queue_sms(to=u.phone, template=template, language=u.language, user=u, complaint=n.complaint,
                          values={"code": code, "link": track_link(code), **values}, event_key=f"n{n.id}:sms")
        elif kind in EMAIL_KINDS and real_email(u.email) and p.email:
            link = staff_link(code) if code else settings.FRONTEND_URL
            queue_email(to=u.email, subject=f"CivicPulse: {n.title}", template=kind, user=u, complaint=n.complaint,
                        body=f"{n.body}\n\nOpen in CivicPulse: {link}\n\n— CivicPulse, GVMC",
                        event_key=f"n{n.id}:email")


# ---------------------------------------------------------------- sending
def _attempt(m, now):
    try:
        if m.channel == Message.Channel.SMS:
            ref = channels.send_sms(m.to, m.template, m.language, m.body, m.variables)
        else:
            ref = channels.send_email(m.to, m.subject, m.body)
    except channels.SendError as exc:
        return _failed(m, now, str(exc), exc.retry)
    except Exception as exc:  # an unexpected bug in a channel must not stop the other messages
        log.exception("sending message %s failed", m.id)
        return _failed(m, now, f"{type(exc).__name__}: {exc}", True)
    m.status, m.sent_at, m.provider_ref, m.attempts = Message.Status.SENT, now, ref[:100], m.attempts + 1
    m.last_error = ""
    m.save(update_fields=["status", "sent_at", "provider_ref", "attempts", "last_error"])
    return True


def _failed(m, now, error, retry):
    m.attempts += 1
    m.last_error = error[:300]
    if retry and m.attempts < MAX_ATTEMPTS:
        m.next_attempt_at = now + timedelta(minutes=BACKOFF_MIN[m.attempts - 1])
    else:
        m.status = Message.Status.FAILED
    m.save(update_fields=["attempts", "last_error", "next_attempt_at", "status"])
    return False


def deliver_pending(now=None, limit=200):
    """Send queued messages that are due. Safe to run from several workers (rows are locked while claimed)."""
    now = now or clock.now()
    sent = failed = 0
    with transaction.atomic():
        claimed = list(Message.objects.select_for_update(skip_locked=True)
                       .filter(status=Message.Status.QUEUED, next_attempt_at__lte=now)
                       .order_by("next_attempt_at", "id")[:limit])
        for m in claimed:
            if _attempt(m, now):
                sent += 1
            else:
                failed += 1
    return {"sent": sent, "failedAttempts": failed,
            "stillQueued": Message.objects.filter(status=Message.Status.QUEUED).count()}


def retry(m):
    m.status, m.attempts, m.next_attempt_at, m.last_error = Message.Status.QUEUED, 0, clock.now(), ""
    m.save(update_fields=["status", "attempts", "next_attempt_at", "last_error"])
    return m


# ---------------------------------------------------------------- sign-in codes (sent at once, never stored)
def send_otp(phone, code, language="en"):
    """Send a sign-in code immediately. The outbox keeps a record with the code hidden. Raises RuntimeError."""
    text, variables, lang = templates.render("otp", language, {"code": code})
    now = clock.now()
    m = Message(channel=Message.Channel.SMS, to=phone, template="otp", language=lang, created_at=now,
                next_attempt_at=now, body=text.replace(code, "••••••"), variables=["••••••"],
                event_key=f"otp:{phone}:{now.timestamp()}")
    try:
        m.provider_ref = channels.send_sms(phone, "otp", lang, text, variables)[:100]
        m.status, m.sent_at, m.attempts = Message.Status.SENT, now, 1
    except channels.SendError as exc:
        m.status, m.attempts, m.last_error = Message.Status.FAILED, 1, str(exc)[:300]
    m.save()
    if m.status == Message.Status.FAILED:
        raise RuntimeError(m.last_error)
    return m


def send_email_code(to, code, user=None, minutes=5):
    """Send a sign-in code by email immediately (like send_otp). The outbox record hides the code."""
    subject = "CivicPulse sign-in code"
    text = (f"{code} is your CivicPulse sign-in code. It is valid for {minutes} minutes.\n\n"
            "Do not share it with anyone. GVMC staff will never ask for it.\n"
            "If you did not try to sign in, change your password and tell your administrator.\n\n— CivicPulse, GVMC")
    now = clock.now()
    m = Message(channel=Message.Channel.EMAIL, to=to, template="otp_email", subject=subject, user=user,
                created_at=now, next_attempt_at=now, body=text.replace(code, "••••••"),
                event_key=f"otp-email:{user.pk if user else to}:{now.timestamp()}"[:120])
    try:
        m.provider_ref = channels.send_email(to, subject, text)[:100]
        m.status, m.sent_at, m.attempts = Message.Status.SENT, now, 1
    except channels.SendError as exc:
        m.status, m.attempts, m.last_error = Message.Status.FAILED, 1, str(exc)[:300]
    m.save()
    if m.status == Message.Status.FAILED:
        raise RuntimeError(m.last_error)
    return m


# ---------------------------------------------------------------- staff daily digest (08:00)
def daily_digest(now=None):
    """One email per staff member with yesterday's unread notifications (if any, and if they want it)."""
    from apps.accounts.models import User

    now = now or clock.now()
    since = now - timedelta(hours=24)
    day = now.date().isoformat()
    staff = list(User.objects.filter(is_active=True).exclude(role=User.Role.CITIZEN))
    prefs = prefs_for([u.id for u in staff])
    queued = 0
    for u in staff:
        if not (real_email(u.email) and prefs[u.id].daily_digest):
            continue
        items = list(Notification.objects.filter(user=u, read_at__isnull=True, created_at__gte=since)[:21])
        if not items:
            continue
        lines = "\n".join(f"• {n.title}" for n in items[:20]) + ("\n• … and more" if len(items) > 20 else "")
        body = (f"Good morning {u.full_name},\n\nYou have {len(items) if len(items) <= 20 else '20+'} unread "
                f"notifications from the last 24 hours:\n\n{lines}\n\nOpen CivicPulse: {settings.FRONTEND_URL}\n")
        if queue_email(to=u.email, subject=f"CivicPulse daily summary – {day}", body=body, template="digest",
                       user=u, event_key=f"digest:{day}:{u.id}"):
            queued += 1
    return {"digests": queued}
