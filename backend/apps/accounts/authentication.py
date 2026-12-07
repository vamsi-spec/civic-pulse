"""
Who is calling, and may they use this endpoint yet?

1. CivicSessionAuthentication (auth plan A2): the website's cookie session (apps/accounts/sessions.py). Requests that
   change something must carry the CSRF token (X-CSRFToken), because browsers send cookies automatically.
2. CivicJWTAuthentication (production phase P2): Bearer tokens, now only for machine clients and for browsers that
   still hold tokens from before A2 (AUTH_ACCEPT_BEARER; switch off once those have expired).

Both apply the same account rules (account_gate):
  - tokens/sessions from before the user's `tokens_valid_after` are refused (sign out everywhere, password change);
  - administrator accounts work only from the allowed networks (phase P7);
  - while a user must change their password, set up two-step sign-in or accept the privacy notice, only the account
    endpoints work; everything else answers 403 with a code the website uses to open the right screen.
"""

from datetime import UTC, datetime

from django.conf import settings
from rest_framework import exceptions
from rest_framework.authentication import SessionAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication

from . import sessions
from .security import ADMIN_NETWORK_MESSAGE, admin_network_ok, needs_mfa_setup

ACCOUNT_PATHS = ("/api/auth/", "/api/privacy/", "/api/public/")  # account setup, privacy rights, public pages


class AccountRequired(exceptions.PermissionDenied):
    default_detail = "Finish setting up your account first."


def account_gate(request, user):
    if user.role == "admin" and not admin_network_ok(request):  # phase P7
        raise exceptions.PermissionDenied({"detail": ADMIN_NETWORK_MESSAGE, "code": "admin_network"})
    if request.path.startswith(ACCOUNT_PATHS):
        return
    if user.must_change_password:
        raise AccountRequired({"detail": "Please choose a new password first.", "code": "password_change_required"})
    if needs_mfa_setup(user):
        raise AccountRequired({"detail": "Please set up two-step sign-in first.", "code": "mfa_setup_required"})
    from apps.privacy.services import privacy_required

    if settings.PRIVACY_CONSENT_REQUIRED and privacy_required(user):  # phase P7 (DPDP Act s.6)
        raise AccountRequired({"detail": "Please read and accept the privacy notice first.",
                               "code": "privacy_required"})
    from .citizens import profile_required

    if profile_required(user):  # registration details (name, address, ward …) not given yet
        raise AccountRequired({"detail": "Please complete your registration details first.",
                               "code": "profile_required"})


def enforce_csrf(request):
    """The CSRF check Django applies to forms, for a DRF request (no check for GET/HEAD/OPTIONS)."""
    SessionAuthentication().enforce_csrf(request)


class CivicSessionAuthentication(SessionAuthentication):
    def authenticate(self, request):
        session = sessions.find(request)
        if session is None:
            return None
        self.enforce_csrf(request)
        account_gate(request, session.user)
        return session.user, session

    def authenticate_header(self, request):
        return 'Session realm="civicpulse"'  # makes DRF answer 401 (not 403) when no one is signed in


class CivicJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        if not settings.AUTH_ACCEPT_BEARER:
            return None
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        issued = token.get("iat")
        issued_at = datetime.fromtimestamp(issued, tz=UTC) if issued else None
        # token times have whole seconds: compare at that resolution, so a token issued just now stays valid
        if user.tokens_valid_after and issued_at and issued_at < user.tokens_valid_after.replace(microsecond=0):
            raise exceptions.AuthenticationFailed("You were signed out. Please sign in again.", code="signed_out")
        account_gate(request, user)
        return user, token


class CsrfProtectedMixin:
    """For sign-in endpoints that run without authentication: still require the CSRF token, so another site cannot
    sign a visitor in to an account of its choosing (login CSRF)."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        enforce_csrf(request)
