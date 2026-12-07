"""
Step-up: prove who you are again before a sensitive action (auth plan A5, gap G10).

A session left open on a ward-office computer must not be enough to export citizens' data, change roles or add a
passkey. Views call `require_recent_sign_in(request)` first; if the session's last proof (sign-in or step-up) is
older than REAUTH_MINUTES, the answer is 403 {"code": "reauth_required", "methods": [...]}. The website then shows a
small dialog (password + second step for staff, SMS code for citizens), calls POST /api/auth/reauth/ and repeats
the request.
"""

from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from . import security as sec


class ReauthRequired(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "reauth_required"

    def __init__(self, data):
        # keep the values as they are: DRF would turn every value (True, lists of numbers) into text
        super().__init__()
        self.detail = data


def methods_for(user):
    if user.role == "citizen":
        return ["sms"]
    out = ["password"]
    if user.passkeys.exists():
        out.append("passkey")
    if user.totp_enabled:
        out.append("totp")
    if sec.staff_email_ok(user):
        out.append("email")
    if sec.staff_sms_ok(user):
        out.append("sms")
    return out


def last_proof(request):
    """When this caller last proved who they are: the session's reauth time, or a token's sign-in time."""
    from .models import UserSession

    auth = request.auth
    if isinstance(auth, UserSession):
        return auth.reauth_at
    try:
        when = auth.get("auth_time") if auth is not None else None  # JWT (machine clients)
    except AttributeError:
        when = None
    return datetime.fromtimestamp(when, tz=UTC) if when else None


def require_recent_sign_in(request, minutes=None):
    minutes = minutes or settings.REAUTH_MINUTES
    when = last_proof(request)
    if when is not None and timezone.now() - when <= timedelta(minutes=minutes):
        return
    raise ReauthRequired({"detail": "For your security, please confirm it is you before doing this.",
                          "code": "reauth_required", "methods": methods_for(request.user),
                          "needsSecondStep": sec.has_second_factor(request.user)})
