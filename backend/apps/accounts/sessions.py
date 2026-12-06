"""
Browser sessions (auth plan A2): the website signs in with a cookie that page scripts cannot read.

* The cookie (`__Host-cp_session` over HTTPS, `cp_session` on plain-HTTP test servers) holds 256 random bits;
  the database keeps only their SHA-256 hash (UserSession.key_hash).
* HttpOnly (no script can read it), SameSite=Lax, Secure over HTTPS, Path=/. Requests that change something also
  need the CSRF token in the X-CSRFToken header (authentication.CivicSessionAuthentication).
* Each role has an idle and an absolute limit (SESSION_POLICY). Activity moves the idle limit, at most once a
  minute (one small UPDATE); background requests (header X-CivicPulse-Background: 1, e.g. the notifications bell)
  do not count as activity, so a page left open still times out.
* A session ends when: the user signs out, signs out everywhere, changes password, is deactivated, has their role
  changed, or a limit passes. Ended sessions are kept (who, device, when, why) for the audit trail.

Views never write the cookie themselves: they call start()/end_current() and SessionCookieMiddleware writes or
deletes the cookie on the way out.
"""

import hashlib
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.middleware.csrf import rotate_token
from django.utils import timezone

TOUCH_EVERY = timedelta(seconds=60)
BACKGROUND_HEADER = "X-CivicPulse-Background"


def cookie_name():
    return "__Host-cp_session" if settings.AUTH_COOKIE_SECURE else "cp_session"


def _hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


def _http(request):
    """The Django HttpRequest behind a DRF Request (attributes set on it are visible to middleware)."""
    return getattr(request, "_request", request)


def policy(role):
    """(idle, absolute) limits for a role."""
    idle, absolute = settings.SESSION_POLICY.get(role) or settings.SESSION_POLICY["default"]
    return timedelta(minutes=idle), timedelta(minutes=absolute)


def device_label(user_agent):
    """'Chrome on Android' style label for the device list; no fingerprinting beyond the User-Agent."""
    ua = user_agent or ""
    browser = next((name for pattern, name in (
        (r"Edg/", "Edge"), (r"OPR/|Opera", "Opera"), (r"SamsungBrowser", "Samsung Internet"),
        (r"Firefox/", "Firefox"), (r"Chrome/|CriOS/", "Chrome"), (r"Safari/", "Safari"),
    ) if re.search(pattern, ua)), "Browser")
    system = next((name for pattern, name in (
        (r"Android", "Android"), (r"iPhone|iPad|iPod", "iPhone/iPad"), (r"Windows", "Windows"),
        (r"Mac OS X|Macintosh", "Mac"), (r"CrOS", "ChromeOS"), (r"Linux", "Linux"),
    ) if re.search(pattern, ua)), "unknown system")
    return f"{browser} on {system}"


def _ip(request):
    from apps.core.audit import client_ip

    return client_ip(_http(request)) or None


def start(request, user, level):
    """Sign `user` in on this browser. Returns the new UserSession; the middleware sets the cookie."""
    from .models import UserSession

    http = _http(request)
    key = secrets.token_urlsafe(32)
    now = timezone.now()
    idle, absolute = policy(user.role)
    ua = http.META.get("HTTP_USER_AGENT", "")[:300]
    ip = _ip(request)
    session = UserSession.objects.create(
        key_hash=_hash(key), user=user, role_at_issue=user.role, auth_level=level, created_at=now, last_seen_at=now,
        reauth_at=now, idle_expires_at=now + idle, absolute_expires_at=now + absolute, user_agent=ua,
        device=device_label(ua), ip_first=ip, ip_last=ip)
    # the session that was on this browser (if any) ends: no session fixation, no two sessions per browser
    old = http.COOKIES.get(cookie_name())
    if old:
        UserSession.objects.filter(key_hash=_hash(old), revoked_at__isnull=True).update(
            revoked_at=now, revoked_reason="signed in again")
    rotate_token(http)  # a new CSRF token at every sign-in
    http.cp_new_session = (key, session)
    http.cp_session = session
    return session


def find(request):
    """The valid session for this request's cookie, or None. Ends sessions that are no longer valid."""
    from .models import UserSession

    http = _http(request)
    key = http.COOKIES.get(cookie_name())
    if not key or len(key) > 100:
        return None
    session = UserSession.objects.select_related("user").filter(key_hash=_hash(key)).first()
    if session is None or session.revoked_at:
        http.cp_clear_cookie = True
        return None
    now, user = timezone.now(), session.user
    reason = None
    if now >= session.absolute_expires_at:
        reason = "time limit reached"
    elif now >= session.idle_expires_at:
        reason = "inactive too long"
    elif not user.is_active:
        reason = "account switched off"
    elif user.tokens_valid_after and session.created_at < user.tokens_valid_after:
        reason = "signed out everywhere"
    elif user.role != session.role_at_issue:
        reason = "role changed"
    elif session.user_agent and device_label(http.META.get("HTTP_USER_AGENT", "")) != session.device:
        reason = "used from a different device"  # auth plan A5: a copied cookie in another browser stops working
    if reason:
        end(session, reason)
        http.cp_clear_cookie = True
        return None
    if now - session.last_seen_at >= TOUCH_EVERY and http.headers.get(BACKGROUND_HEADER) != "1":
        idle, _ = policy(user.role)
        session.last_seen_at, session.idle_expires_at, session.ip_last = now, now + idle, _ip(request)
        UserSession.objects.filter(pk=session.pk).update(
            last_seen_at=session.last_seen_at, idle_expires_at=session.idle_expires_at, ip_last=session.ip_last)
    http.cp_session = session
    return session


def end(session, reason):
    from .models import UserSession

    UserSession.objects.filter(pk=session.pk, revoked_at__isnull=True).update(
        revoked_at=timezone.now(), revoked_reason=reason[:60])


def end_current(request, reason="signed out"):
    """Sign this browser out (works without a valid session, e.g. after it timed out)."""
    from .models import UserSession

    http = _http(request)
    key = http.COOKIES.get(cookie_name())
    if key:
        UserSession.objects.filter(key_hash=_hash(key), revoked_at__isnull=True).update(
            revoked_at=timezone.now(), revoked_reason=reason[:60])
    http.cp_clear_cookie = True


def end_all(user, reason, keep=None):
    """End every session of `user` (except `keep`). Returns how many were ended."""
    from .models import UserSession

    qs = UserSession.objects.filter(user=user, revoked_at__isnull=True)
    if keep is not None:
        qs = qs.exclude(pk=keep.pk)
    return qs.update(revoked_at=timezone.now(), revoked_reason=reason[:60])


def expires_at(session):
    return min(session.idle_expires_at, session.absolute_expires_at)


def info(session):
    """What the website needs to warn before a timeout."""
    return {"expiresAt": expires_at(session).isoformat(), "idleMinutes": int(policy(session.role_at_issue)[0]
                                                                            .total_seconds() // 60),
            "absoluteExpiresAt": session.absolute_expires_at.isoformat(), "device": session.device,
            "level": session.auth_level}


class SessionCookieMiddleware:
    """Writes the session cookie after a sign-in, deletes it after a sign-out or an ended session, and tells the
    website when the session will time out (X-Session-Expires)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        new = getattr(request, "cp_new_session", None)
        if new:
            key, session = new
            response.set_cookie(
                cookie_name(), key, max_age=int((session.absolute_expires_at - timezone.now()).total_seconds()),
                secure=settings.AUTH_COOKIE_SECURE, httponly=True, samesite="Lax", path="/")
        elif getattr(request, "cp_clear_cookie", False):
            response.delete_cookie(cookie_name(), path="/", samesite="Lax")
        session = getattr(request, "cp_session", None)
        if session is not None and not getattr(request, "cp_clear_cookie", False) or new:
            response["X-Session-Expires"] = expires_at(session).isoformat()
            response["Cache-Control"] = "no-store"  # signed-in answers are never cached by browsers or proxies
        return response
