"""
Delivery channels (phase P4). SMS_BACKEND chooses the SMS gateway:

    console  write the message to the log (development, demo, and production until DLT registration is done)
    msg91    MSG91 Flow API with DLT template IDs (MSG91_AUTH_KEY, SMS_TEMPLATE_IDS)
    fast2sms Fast2SMS OTP route (FAST2SMS_API_KEY): real sign-in codes without our own DLT registration, using
             Fast2SMS's pre-approved template "Your OTP: {#var#}". Other texts are not sent (marked failed).

Email uses Django's EMAIL_BACKEND (SMTP in production). With EMAIL_REAL_ADDRESSES set, only those addresses
(or @domains) get real emails; the rest are logged.
"""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings
from django.core.mail import EmailMessage

log = logging.getLogger("civicpulse.notifications")


class SendError(Exception):
    """A failed delivery. retry=False for problems a retry cannot fix (bad number, missing template)."""

    def __init__(self, message, retry=True):
        super().__init__(message)
        self.retry = retry


def mask(phone):
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    return f"+91 •••••{digits[-5:]}" if len(digits) >= 5 else "•••"


def template_id(key, language):
    ids = settings.SMS_TEMPLATE_IDS.get(key) or {}
    return ids.get(language) or ids.get("en")


def _ten(phone):
    return "".join(ch for ch in str(phone or "") if ch.isdigit())[-10:]


def real_sms(to):
    """True when a text to this number really goes out. With SMS_REAL_NUMBERS set (testing with a real gateway),
    only those numbers get real texts; the rest, such as made-up demo staff numbers, stay in the log and the code
    is shown on screen, so a stranger who owns a demo number never gets messages."""
    if settings.SMS_BACKEND == "console":
        return False
    allowed = {_ten(n) for n in settings.SMS_REAL_NUMBERS if _ten(n)}
    return not allowed or _ten(to) in allowed


def send_sms(to, key, language, text, variables):
    """Send one SMS; returns the gateway's reference. Raises SendError."""
    backend = settings.SMS_BACKEND if real_sms(to) else "console"
    if backend == "console":
        log.warning("SMS to %s [%s/%s]: %s", mask(to), key, language, text)
        return "console"
    if backend == "msg91":
        return _msg91(to, key, language, variables)
    if backend == "fast2sms":
        return _fast2sms(to, key, variables)
    raise SendError(f"Unknown SMS_BACKEND {backend!r}.", retry=False)


def _msg91(to, key, language, variables):
    tid = template_id(key, language)
    if not tid:
        raise SendError(f"No DLT template ID for '{key}' ({language}). Add it to SMS_TEMPLATE_IDS.", retry=False)
    if not settings.MSG91_AUTH_KEY:
        raise SendError("MSG91_AUTH_KEY is not set.", retry=False)
    digits = "".join(ch for ch in str(to) if ch.isdigit())[-10:]
    if len(digits) != 10:
        raise SendError("Not a 10-digit Indian mobile number.", retry=False)
    recipient = {"mobiles": f"91{digits}", **{f"VAR{i}": v for i, v in enumerate(variables, start=1)}}
    body = json.dumps({"template_id": tid, "short_url": "0", "recipients": [recipient]}).encode()
    req = urllib.request.Request(settings.MSG91_URL, data=body, method="POST", headers={
        "authkey": settings.MSG91_AUTH_KEY, "accept": "application/json", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            reply = json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as exc:
        raise SendError(f"Gateway HTTP {exc.code}", retry=exc.code >= 500 or exc.code == 429) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SendError(f"Gateway unreachable: {exc}") from exc
    if reply.get("type") != "success":
        raise SendError(f"Gateway refused: {reply.get('message') or reply}")
    return str(reply.get("message") or reply.get("request_id") or "msg91")


def _fast2sms(to, key, variables):
    """Fast2SMS OTP route. It needs a completed KYC and a first wallet top-up of at least Rs 100 (Fast2SMS rules)."""
    if key != "otp":  # the OTP route takes only a number; complaint updates need DLT templates (msg91)
        raise SendError("Fast2SMS sends sign-in codes only. Complaint texts need GVMC's DLT templates (msg91).",
                        retry=False)
    if not settings.FAST2SMS_API_KEY:
        raise SendError("FAST2SMS_API_KEY is not set.", retry=False)
    digits = "".join(ch for ch in str(to) if ch.isdigit())[-10:]
    code = str(variables[0]) if variables else ""
    if len(digits) != 10 or not code.isdigit():
        raise SendError("Not a 10-digit Indian mobile number, or the code is not numeric.", retry=False)
    body = json.dumps({"route": "otp", "variables_values": code, "numbers": digits}).encode()
    req = urllib.request.Request(settings.FAST2SMS_URL, data=body, method="POST", headers={
        "authorization": settings.FAST2SMS_API_KEY, "accept": "application/json", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            reply = json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:  # Fast2SMS explains refusals in the body: 412 bad key, 996 KYC, 999 wallet, 995 too many to one number
            detail = json.loads(exc.read() or b"{}").get("message")
        except ValueError:
            detail = None
        raise SendError(f"Fast2SMS HTTP {exc.code}: {detail or 'refused'}",
                        retry=exc.code >= 500 or exc.code == 429) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SendError(f"Gateway unreachable: {exc}") from exc
    if reply.get("return") is not True:
        raise SendError(f"Fast2SMS refused: {reply.get('message') or reply}", retry=False)
    return str(reply.get("request_id") or "fast2sms")


CONSOLE_EMAIL = ("console", "locmem", "dummy", "filebased")


def _email_allowed(to):
    allowed = [a.strip().lower() for a in settings.EMAIL_REAL_ADDRESSES if a.strip()]
    to = str(to or "").strip().lower()
    return not allowed or any(to == a or (a.startswith("@") and to.endswith(a)) for a in allowed)


def real_email_to(to):
    """True when an email to this address really reaches an inbox: a real mail server is set (SMTP), the address
    is real, and (while testing) it is on EMAIL_REAL_ADDRESSES. Demo accounts use made-up addresses."""
    backend = settings.EMAIL_BACKEND.rsplit(".", 2)[-2] if "." in settings.EMAIL_BACKEND else settings.EMAIL_BACKEND
    return bool(to) and not str(to).endswith(".invalid") and backend not in CONSOLE_EMAIL and _email_allowed(to)


def send_email(to, subject, body):
    if not _email_allowed(to):  # testing with a real mail server: other addresses stay in the log
        log.warning("Email to %s not sent (not on EMAIL_REAL_ADDRESSES): %s", to, subject)
        return "console"
    try:
        sent = EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, [to]).send()
    except Exception as exc:  # SMTP errors vary by server; all are worth a retry
        raise SendError(f"Email failed: {exc}") from exc
    if not sent:
        raise SendError("Email backend did not send the message.")
    return "email"
