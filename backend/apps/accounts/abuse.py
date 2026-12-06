"""
Brute force, credential stuffing and SMS abuse (auth plan A3). Counters live in the shared cache (Redis in production),
keyed by a hash of the email (so unknown emails are treated exactly like real ones and nothing reveals which exist),
by IP address, and for the whole site.

Sign-in (staff):
  * 5 failures for one email within 15 min -> a growing wait (1, 2, 4 … 30 s) before the next try, and the
    proof-of-work check (altcha.py). No hard lock: an outsider cannot lock the Commissioner out by typing wrong
    passwords (gap G6).
  * 20 failures from one IP within 15 min -> the check on every try from that IP; 100 -> that IP is blocked for 1 h.
  * 20 failures for one email in a day -> real attack: locked for 1 hour, the user is emailed, administrators are
    told, the event is audited. A password reset link unlocks it.
SMS codes (citizens):
  * per number: 3 per 15 min (P2) and 10 per day; per IP: the check from the 3rd code in an hour;
  * the whole site: SMS_DAILY_LIMIT texts a day (paid messages); at 100% codes are refused until midnight.
"""

import hashlib
import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from apps.core import metrics

log = logging.getLogger("civicpulse.security")

WINDOW_S = 15 * 60
DAY_S = 24 * 3600
SOFT_LIMIT = 5        # per email in 15 min: waits + check
IP_CHALLENGE = 20     # per IP in 15 min: check
IP_BLOCK = 100        # per IP in 15 min: blocked 1 h
DAILY_LOCK = 20       # per email per day: locked 1 h
LOCK_S = 3600
MAX_WAIT_S = 30


def _ident(email):
    return hashlib.sha256(str(email or "").strip().lower().encode()).hexdigest()[:32]


def _incr(key, ttl):
    cache.add(key, 0, ttl)
    try:
        return cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, ttl)
        return 1


def _count(key):
    return cache.get(key) or 0


def _keys(email, ip):
    i = _ident(email)
    return {"acct": f"civicpulse:auth:fail:{i}", "day": f"civicpulse:auth:faild:{i}",
            "wait": f"civicpulse:auth:wait:{i}", "lock": f"civicpulse:auth:lock:{i}",
            "ip": f"civicpulse:auth:failip:{ip}", "ipblock": f"civicpulse:auth:ipblock:{ip}"}


def check_login(email, ip, solution=None):
    """Before checking a password. Returns None (go ahead) or (status, body) to answer instead."""
    from . import altcha

    k = _keys(email, ip)
    if cache.get(k["ipblock"]):
        return 429, {"detail": "Too many failed sign-ins from your network. Please try again in an hour.",
                     "code": "ip_blocked"}
    if cache.get(k["lock"]):
        return 423, {"detail": "This account is locked for an hour after many failed sign-ins. "
                               "Reset your password to unlock it now.", "code": "locked"}
    wait = (cache.get(k["wait"]) or 0) - timezone.now().timestamp()
    if wait > 0:
        return 429, {"detail": f"Please wait {int(wait) + 1} seconds before trying again.", "code": "slow_down",
                     "retryAfter": int(wait) + 1}
    if _count(k["acct"]) >= SOFT_LIMIT or _count(k["ip"]) >= IP_CHALLENGE:
        if not altcha.verify(solution):
            return 401, {"detail": "Please wait a moment while we check this browser.", "code": "challenge_required",
                         "challenge": altcha.create()}
    return None


def login_failed(email, ip, user=None, request=None):
    k = _keys(email, ip)
    n = _incr(k["acct"], WINDOW_S)
    day = _incr(k["day"], DAY_S)
    per_ip = _incr(k["ip"], WINDOW_S)
    metrics.count_event("login_fail")
    if n >= SOFT_LIMIT:
        cache.set(k["wait"], timezone.now().timestamp() + min(2 ** (n - SOFT_LIMIT), MAX_WAIT_S), WINDOW_S)
    if per_ip >= IP_BLOCK and cache.add(k["ipblock"], 1, LOCK_S):
        metrics.count_event("ip_blocked")
        log.warning("IP %s blocked for an hour after %s failed sign-ins", ip, per_ip)
    if day >= DAILY_LOCK and cache.add(k["lock"], 1, LOCK_S):
        metrics.count_event("locked")
        log.warning("sign-in locked for an hour after %s failures in a day", day)
        if user is not None:
            user.locked_until = timezone.now() + timedelta(seconds=LOCK_S)
            user.save(update_fields=["locked_until"])
            _tell_about_lock(user, request)


def login_ok(email, ip):
    k = _keys(email, ip)
    cache.delete_many([k["acct"], k["wait"], k["day"]])
    metrics.count_event("login_ok")


def unlock(email):
    """A password set through a reset link unlocks the account."""
    k = _keys(email, "-")
    cache.delete_many([k["acct"], k["wait"], k["day"], k["lock"]])


def _tell_about_lock(user, request):
    from apps.core.audit import client_ip
    from apps.core.models import AuditLog

    from apps.core import clock

    from .notices import email_user, tell_admins

    email_user(user, "account_locked", "CivicPulse: your account was locked for an hour",
               "Someone tried to sign in to your CivicPulse account many times today with a wrong password, so it is "
               "locked for an hour. A password reset link unlocks it at once.")
    tell_admins("Account locked", f"{user.full_name or user.email}: many failed sign-ins in a day (possible attack).")
    if request is not None:
        AuditLog.objects.create(at=clock.now(), actor=user, actor_name=user.full_name or user.email, role=user.role,
                                action="Account locked", entity="User", entity_id=user.staff_code or str(user.pk),
                                details="20 failed sign-ins in a day", ip=client_ip(request))


# ---------------------------------------------------------------- SMS codes
def check_otp(phone, ip, solution=None):
    """Before sending an SMS code. Returns None or (status, body)."""
    from . import altcha

    day_key = f"civicpulse:otp:day:{phone}"
    if _count(day_key) >= settings.OTP_PER_NUMBER_DAY:
        return 429, {"detail": "Too many codes sent to this number today. Please try again tomorrow.",
                     "code": "otp_daily"}
    if sms_budget_used() >= settings.SMS_DAILY_LIMIT:
        return 503, {"detail": "Text messages are not available right now. Please try again later.",
                     "code": "sms_budget"}
    if _count(f"civicpulse:otp:ip:{ip}") >= settings.OTP_CHALLENGE_AFTER and not altcha.verify(solution):
        return 401, {"detail": "Please wait a moment while we check this browser.", "code": "challenge_required",
                     "challenge": altcha.create()}
    return None


def otp_sent(phone, ip):
    _incr(f"civicpulse:otp:day:{phone}", DAY_S)
    _incr(f"civicpulse:otp:ip:{ip}", 3600)
    used = _incr(_budget_key(), DAY_S + 3600)
    metrics.count_event("otp_sent")
    if used == int(settings.SMS_DAILY_LIMIT * 0.8):
        log.warning("SMS budget: %s of %s sign-in texts used today", used, settings.SMS_DAILY_LIMIT)


def _budget_key():
    return f"civicpulse:sms:budget:{timezone.localdate():%Y%m%d}"


def sms_budget_used():
    return _count(_budget_key())
