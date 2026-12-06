"""
Delivery channels (phase P4). SMS_BACKEND chooses the SMS gateway:

    console  write the message to the log (development, demo, and production until DLT registration is done)
    msg91    MSG91 Flow API with DLT template IDs (MSG91_AUTH_KEY, SMS_TEMPLATE_IDS)

Email uses Django's EMAIL_BACKEND (SMTP in production).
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


def send_sms(to, key, language, text, variables):
    """Send one SMS; returns the gateway's reference. Raises SendError."""
    backend = settings.SMS_BACKEND
    if backend == "console":
        log.warning("SMS to %s [%s/%s]: %s", mask(to), key, language, text)
        return "console"
    if backend == "msg91":
        return _msg91(to, key, language, variables)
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


def send_email(to, subject, body):
    try:
        sent = EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, [to]).send()
    except Exception as exc:  # SMTP errors vary by server; all are worth a retry
        raise SendError(f"Email failed: {exc}") from exc
    if not sent:
        raise SendError("Email backend did not send the message.")
    return "email"
