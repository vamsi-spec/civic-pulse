"""
Account security (production phase P2): two-factor codes, one-time codes and links, lockout, phone numbers.

* TOTP two-factor codes follow RFC 6238 (30-second steps, 6 digits, SHA-1), the standard used by Google
  Authenticator, Microsoft Authenticator and others. Implemented here so no extra package is needed.
* One-time secrets (SMS codes, setup and reset links) are stored only as SHA-256 hashes.
* Failed sign-ins lock an account for a while; the counts live on the user row, so they survive restarts.
"""

import base64
import hashlib
import hmac
import logging
import re
import secrets
import struct
import time
from datetime import timedelta
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.utils import timezone

log = logging.getLogger("civicpulse.security")

# ---------------------------------------------------------------- TOTP (RFC 6238)
STEP_S, DIGITS = 30, 6


def new_totp_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _hotp(secret, counter):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 10 ** DIGITS
    return f"{code:0{DIGITS}d}"


def totp_now(secret, at=None):
    return _hotp(secret, int((at or time.time()) // STEP_S))


def totp_matches(secret, code, at=None, window=1):
    """True if `code` is valid now or one step either side (allows for phone clock drift)."""
    code = re.sub(r"\s", "", str(code or ""))
    if not secret or not code.isdigit() or len(code) != DIGITS:
        return False
    step = int((at or time.time()) // STEP_S)
    return any(hmac.compare_digest(_hotp(secret, step + d), code) for d in range(-window, window + 1))


def totp_step_of(secret, code, at=None, window=1):
    """The 30-second step `code` belongs to (now, or one step either side), or None if it matches none."""
    code = re.sub(r"\s", "", str(code or ""))
    if not secret or not code.isdigit() or len(code) != DIGITS:
        return None
    step = int((at or time.time()) // STEP_S)
    for d in range(-window, window + 1):
        if hmac.compare_digest(_hotp(secret, step + d), code):
            return step + d
    return None


def totp_accept(user, code, at=None):
    """Auth plan A1: check a code AND refuse any code from a step already used, so a code seen over a shoulder or
    phished cannot be used again within its 90-second window. The database update is conditional, so two requests
    racing with the same code cannot both pass."""
    from .models import User

    step = totp_step_of(user.totp_secret, code, at=at)
    if step is None or step <= (user.totp_last_step or 0):
        return False
    if not User.objects.filter(pk=user.pk, totp_last_step__lt=step).update(totp_last_step=step):
        return False
    user.totp_last_step = step
    return True


def spend_password_time(password):
    """Auth plan A1: hash the password anyway when the email is unknown, so the reply takes as long as a real check
    and timing does not reveal which emails have accounts (same idea as Django's ModelBackend)."""
    from .models import User

    User().set_password(password)


def totp_uri(secret, account, issuer="CivicPulse"):
    return (f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}"
            f"&algorithm=SHA1&digits={DIGITS}&period={STEP_S}")


def qr_svg(text):
    """QR code as an SVG string (segno), or None if the package is not installed yet."""
    try:
        import io

        import segno
    except ImportError:
        return None
    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="svg", scale=5, border=2, dark="#1B2733")
    return buf.getvalue().decode()


# ---------------------------------------------------------------- one-time secrets
def digest(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def new_link_token():
    return secrets.token_urlsafe(32)


def new_sms_code():
    return f"{secrets.randbelow(10 ** 6):06d}"


MFA_SALT = "civicpulse.mfa-ticket"
MFA_TICKET_S = 300


def mfa_ticket(user):
    """Short-lived proof that the password step passed; exchanged for tokens with a valid 2FA code."""
    return signing.dumps({"u": user.pk, "p": user.password[-12:]}, salt=MFA_SALT)


def read_mfa_ticket(ticket):
    from .models import User

    try:
        data = signing.loads(ticket, salt=MFA_SALT, max_age=MFA_TICKET_S)
    except signing.BadSignature:
        return None
    user = User.objects.filter(pk=data.get("u"), is_active=True).first()
    return user if user and user.password[-12:] == data.get("p") else None


# ---------------------------------------------------------------- lockout
def lock_policy():
    return getattr(settings, "LOGIN_MAX_FAILURES", 5), timedelta(minutes=getattr(settings, "LOGIN_LOCK_MINUTES", 15))


def is_locked(user):
    return bool(user.locked_until and user.locked_until > timezone.now())


def register_failure(user):
    limit, lock_for = lock_policy()
    user.failed_logins += 1
    if user.failed_logins >= limit:
        user.locked_until = timezone.now() + lock_for
        user.failed_logins = 0
        log.warning("account locked after %s failed sign-ins: user %s", limit, user.pk)
    user.save(update_fields=["failed_logins", "locked_until"])


def register_success(user):
    if user.failed_logins or user.locked_until:
        user.failed_logins, user.locked_until = 0, None
        user.save(update_fields=["failed_logins", "locked_until"])


# ---------------------------------------------------------------- second step (auth plan A4)
def staff_sms_ok(user):
    """Staff with a registered mobile get a sign-in code by SMS as their second step (government-portal style)."""
    return bool(getattr(settings, "STAFF_SMS_OTP", True) and user.role != "citizen" and user.phone)


def staff_email_ok(user):
    """Staff can get the same sign-in code by email (STAFF_EMAIL_OTP)."""
    return bool(getattr(settings, "STAFF_EMAIL_OTP", True) and user.role != "citizen" and user.email
                and not user.email.endswith(".invalid"))


def has_second_factor(user):
    return bool(user.totp_enabled or user.passkeys.exists() or staff_sms_ok(user) or staff_email_ok(user))


def methods(user):
    """The second steps this account can use at sign-in, most phishing-resistant first."""
    from .models import RecoveryCode

    out = ["passkey"] if user.passkeys.exists() else []
    if user.totp_enabled:
        out.append("totp")
    if staff_email_ok(user):
        out.append("email")
    if staff_sms_ok(user):
        out.append("sms")
    if RecoveryCode.objects.filter(user=user, used_at__isnull=True).exists():
        out.append("recovery")
    return out


STAFF_SMS_TTL = timedelta(minutes=5)
STAFF_SMS_ATTEMPTS = 3


def staff_sms_code(user, ip=None):
    """A new 6-digit code for a staff member's second step, sent by SMS or email (kept apart from citizen codes)."""
    from .models import OneTimeCode

    code = new_sms_code()
    OneTimeCode.objects.filter(purpose=OneTimeCode.Purpose.SMS_LOGIN, user=user, phone="",
                               used_at__isnull=True).update(used_at=timezone.now())
    OneTimeCode.objects.create(purpose=OneTimeCode.Purpose.SMS_LOGIN, user=user, phone="", secret_hash=digest(code),
                               expires_at=timezone.now() + STAFF_SMS_TTL, ip=ip)
    return code


def staff_sms_accept(user, code):
    from .models import OneTimeCode

    entry = OneTimeCode.objects.filter(purpose=OneTimeCode.Purpose.SMS_LOGIN, user=user, phone="",
                                       used_at__isnull=True, expires_at__gt=timezone.now()).first()
    if entry is None:
        return False
    entry.attempts += 1
    ok = hmac.compare_digest(entry.secret_hash, digest(str(code or "").strip()))
    if ok or entry.attempts >= STAFF_SMS_ATTEMPTS:
        entry.used_at = timezone.now()
    entry.save(update_fields=["attempts", "used_at"])
    return ok


def mfa_due_by(user):
    """When this user must have a second step (None if their role does not need one, or they have one).
    Each role gets MFA_GRACE_DAYS from MFA_POLICY_START (or from when the account was made, if later)."""
    from datetime import date, datetime
    from datetime import time as dtime

    if user.role not in getattr(settings, "MFA_REQUIRED_ROLES", ()) or has_second_factor(user):
        return None
    start = date.fromisoformat(settings.MFA_POLICY_START)
    joined = timezone.localtime(user.date_joined).date() if user.date_joined else start
    days = settings.MFA_GRACE_DAYS.get(user.role, 0)
    due = max(start, joined) + timedelta(days=days)
    return timezone.make_aware(datetime.combine(due, dtime.min))


def needs_mfa_setup(user):
    """True once the grace period is over and there is still no second step: only account pages work then."""
    due = mfa_due_by(user)
    return due is not None and timezone.now() >= due


def _recovery_hash(code, secret_key=None):
    key = hashlib.sha256(f"recovery:{secret_key or settings.SECRET_KEY}".encode()).digest()
    clean = re.sub(r"[^0-9A-Z]", "", str(code or "").upper())
    return hmac.new(key, clean.encode(), hashlib.sha256).hexdigest()


def _recovery_hashes(code):
    """The code's hash under the current secret key and any old keys still accepted during a key rotation
    (SECRET_KEY_FALLBACKS, docs/runbooks/rotate-secrets.md), so printed recovery codes keep working."""
    keys = [settings.SECRET_KEY, *getattr(settings, "SECRET_KEY_FALLBACKS", [])]
    return [_recovery_hash(code, k) for k in keys]


RECOVERY_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # no 0/O, 1/I: easy to read from paper


def new_recovery_codes(user, count=10):
    """Replace the user's recovery codes with `count` new ones (50 random bits each). Returned once, never stored."""
    from .models import RecoveryCode

    codes = ["".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(10)) for _ in range(count)]
    codes = [f"{c[:5]}-{c[5:]}" for c in codes]
    now = timezone.now()
    RecoveryCode.objects.filter(user=user).delete()
    RecoveryCode.objects.bulk_create([RecoveryCode(user=user, code_hash=_recovery_hash(c), created_at=now)
                                      for c in codes])
    return codes


def use_recovery_code(user, code):
    """True (once) for an unused recovery code of this user."""
    from .models import RecoveryCode

    return bool(RecoveryCode.objects.filter(user=user, code_hash__in=_recovery_hashes(code), used_at__isnull=True)
                .update(used_at=timezone.now()))


def recovery_codes_left(user):
    return user.recovery_codes.filter(used_at__isnull=True).count()


def reset_factors(user):
    """Lost phone: remove every second step (the user sets one up again at the next sign-in)."""
    user.totp_enabled, user.totp_secret, user.totp_last_step = False, "", 0
    user.save(update_fields=["totp_enabled", "totp_secret", "totp_last_step"])
    user.passkeys.all().delete()
    user.recovery_codes.all().delete()


# ---------------------------------------------------------------- phone numbers (India)
def normalize_phone(raw):
    """'+91 98480 22338', '098480 22338', '9848022338' -> '+919848022338'; None if not an Indian mobile."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return f"+91{digits}" if re.fullmatch(r"[6-9]\d{9}", digits) else None


def citizen_email_for(phone):
    """Citizens sign in with their phone; the account still needs a unique email, so use a reserved domain."""
    return f"{phone.lstrip('+')}@phone.civicpulse.invalid"


def mask_phone(phone):
    return f"{phone[:3]} ••••• {phone[-4:]}" if phone else ""


def mask_email(email):
    name, _, domain = str(email or "").partition("@")
    return f"{name[:2]}•••@{domain}" if domain else ""


# ---------------------------------------------------------------- outgoing messages
def admin_network_ok(request):
    """Phase P7: administrator accounts work only from the networks in ADMIN_ALLOWED_NETWORKS (office, VPN).
    Empty setting = no restriction (development, demo)."""
    import ipaddress

    from apps.core.audit import client_ip

    nets = getattr(settings, "ADMIN_ALLOWED_NETWORKS", ())
    if not nets:
        return True
    try:
        ip = ipaddress.ip_address(client_ip(request) or "")
    except ValueError:
        return False
    return any(ip in ipaddress.ip_network(n, strict=False) for n in nets)


ADMIN_NETWORK_MESSAGE = "Administrator accounts can only be used from the office network or VPN."


def send_sms(phone, code, language="en"):
    """Send a sign-in code (kept for older callers; the outbox does the work since phase P4)."""
    from apps.notifications.outbox import send_otp

    return send_otp(phone, code, language)


def frontend_link(path):
    return f"{settings.FRONTEND_URL.rstrip('/')}/{path.lstrip('/')}"
