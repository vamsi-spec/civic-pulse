"""
Sign-in and account security endpoints (production phase P2).

Staff:    email + password (+ 6-digit authenticator code when two-step sign-in is on); lockout after failures;
          setup and reset links; forced password change; sign out of this or all devices.
Citizens: mobile number + 6-digit SMS code; no password.

Auth plan A2: a successful sign-in starts a cookie session (sessions.py); the answer carries the user, not tokens.
JWT tokens are added only with AUTH_ISSUE_JWT (machine clients). Sign-in endpoints require the CSRF token, which the
website gets from GET /api/auth/session/.
"""

import logging
from datetime import timedelta

from apps.core.audit import client_ip
from apps.core.models import AuditLog
from apps.core.modes import is_production
from django.conf import settings
from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core import clock, metrics
from apps.notifications.channels import real_sms

from . import abuse, captcha, notices, sessions
from . import security as sec
from .authentication import CsrfProtectedMixin
from .models import OneTimeCode, User, UserSession
from .serializers import UserSerializer

log = logging.getLogger("civicpulse.security")
BAD_LOGIN = "Email or password is incorrect."
OTP_TTL, OTP_ATTEMPTS, OTP_PER_PHONE, OTP_WINDOW = timedelta(minutes=5), 3, 3, timedelta(minutes=15)
OTP_COOKIE = "cp_otp"


def same_browser(request, entry):
    try:
        data = signing.loads(request.COOKIES.get(OTP_COOKIE, ""), salt=OTP_COOKIE, max_age=OTP_TTL.total_seconds())
    except signing.BadSignature:
        return False
    return data.get("i") == entry.pk


LINK_TTL = {OneTimeCode.Purpose.SETUP: timedelta(hours=72), OneTimeCode.Purpose.RESET: timedelta(hours=1)}


def find_staff(identifier):
    """A staff account by registered mobile number, employee ID (e.g. U024) or email. Citizens use SMS codes."""
    ident = identifier.strip()
    if not ident:
        return None
    if "@" in ident:  # any role: citizens made by SMS code have no password, so this needs no role filter
        return User.objects.filter(email__iexact=ident).first()
    staff = User.objects.exclude(role=User.Role.CITIZEN)
    phone = sec.normalize_phone(ident)
    if phone:
        return staff.filter(phone=phone).first()
    return staff.filter(staff_code__iexact=ident).first()


def audit(request, user, action, details=""):
    AuditLog.objects.create(at=clock.now(), actor=user, actor_name=user.full_name or sec.mask_phone(user.phone),
                            role=user.role, action=action, entity="User", entity_id=user.staff_code or str(user.pk),
                            details=details, ip=client_ip(request))


def issue_tokens(user):
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role  # handy for debugging; permissions always re-read the database
    refresh["auth_time"] = int(timezone.now().timestamp())  # auth plan A1: refreshing never extends past the limit
    update_last_login(None, user)
    return {"access": str(refresh.access_token), "refresh": str(refresh), "user": UserSerializer(user).data}


def signed_in(request, user, level, **extra):
    """Answer to a successful sign-in: start the cookie session (auth plan A2); tokens only for machine clients."""
    session = sessions.start(request, user, level)
    update_last_login(None, user)
    _tell_if_new_device(user, session)
    body = {"user": UserSerializer(user).data, "session": sessions.info(session), **extra}
    if settings.AUTH_ISSUE_JWT:
        body.update({k: v for k, v in issue_tokens(user).items() if k != "user"})
    return Response(body)


def _after_password_sign_in(request, user, password):
    """Auth plan A6: an old password found in a breach must be changed at once; the emergency account raises the
    alarm. Called after the password was accepted, so `password` is the real one (checked, never stored)."""
    if user.is_break_glass:
        from .lifecycle import break_glass_used

        break_glass_used(request, user)
    if settings.BREACHED_PASSWORD_CHECK == "off":
        return
    due = user.password_checked_at is None or \
        timezone.now() - user.password_checked_at > timedelta(days=settings.BREACHED_RECHECK_DAYS)
    if not due:
        return
    from .breached import times_breached

    n = times_breached(password)
    if n is None:
        return  # could not check now: try again at the next sign-in
    user.password_checked_at = timezone.now()
    fields = ["password_checked_at"]
    if n:
        user.must_change_password = True
        fields.append("must_change_password")
        log.warning("password of user %s found in breach lists: change required", user.pk)
        notices.email_user(user, "password_breached", "CivicPulse: please choose a new password",
                           "Your CivicPulse password has appeared in a data breach on another website, so attackers "
                           "may try it. You will be asked to choose a new one when you sign in.")
    user.save(update_fields=fields)


def _tell_if_new_device(user, session):
    """Auth plan A5: staff are emailed when their account is used on a device it was never used on before."""
    if user.role == User.Role.CITIZEN:
        return
    earlier = UserSession.objects.filter(user=user).exclude(pk=session.pk)
    if not earlier.exists() or earlier.filter(device=session.device).exists():
        return  # the first sign-in ever, or a device seen before
    metrics.count_event("new_device")
    when = timezone.localtime(session.created_at).strftime("%d %b %Y, %I:%M %p")
    notices.email_user(user, "new_device", f"CivicPulse: sign-in on a new device ({session.device})",
                       f"Your CivicPulse account was signed in on {session.device} on {when} (address "
                       f"{session.ip_first or 'unknown'}). If this was you, there is nothing to do.")


def level_of(user):
    from .models import UserSession

    return UserSession.Level.TWO_STEP if user.totp_enabled else UserSession.Level.PASSWORD


def password_problems(password, user):
    try:
        validate_password(password, user)
    except ValidationError as exc:
        return " ".join(exc.messages)
    return None


def issue_link(request, user, purpose):
    """Create a setup or reset link, email it, and return it (an admin may also pass it on directly)."""
    token = sec.new_link_token()
    OneTimeCode.objects.filter(user=user, purpose=purpose, used_at__isnull=True).update(used_at=timezone.now())
    OneTimeCode.objects.create(purpose=purpose, user=user, secret_hash=sec.digest(token), ip=client_ip(request),
                               expires_at=timezone.now() + LINK_TTL[purpose])
    page = "account/setup" if purpose == OneTimeCode.Purpose.SETUP else "account/reset"
    link = sec.frontend_link(f"{page}?token={token}")
    hours = int(LINK_TTL[purpose].total_seconds() // 3600)
    subject = ("Set up your CivicPulse account" if purpose == OneTimeCode.Purpose.SETUP
               else "Reset your CivicPulse password")
    body = (f"Hello {user.full_name},\n\nOpen this link to choose your password (valid for {hours} hours):\n{link}\n\n"
            "If you did not expect this email, ignore it.\n\nCivicPulse")
    if not user.email.endswith(".invalid"):
        try:
            from apps.notifications.channels import send_email

            send_email(user.email, subject, body)
        except Exception:  # noqa: BLE001 - mail problems must not break account creation; the link is returned
            log.exception("could not send %s email to user %s", purpose, user.pk)
    return link


def find_link(token, purposes=(OneTimeCode.Purpose.SETUP, OneTimeCode.Purpose.RESET)):
    code = OneTimeCode.objects.select_related("user").filter(secret_hash=sec.digest(token or ""), purpose__in=purposes,
                                                              used_at__isnull=True).first()
    return code if code and code.expires_at > timezone.now() and code.user and code.user.is_active else None


# ================================================================== staff sign-in
@extend_schema(tags=["auth"])
class LoginView(CsrfProtectedMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "login"

    @extend_schema(summary="Sign in with email and password. With two-step sign-in on, the answer asks for a code",
                   request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        # staff sign in with their registered mobile number, employee ID or email (government-portal style)
        identifier = str(request.data.get("identifier", request.data.get("email", ""))).strip()
        password = str(request.data.get("password", ""))
        ip = client_ip(request) or "-"
        captcha.check(request)
        user = find_staff(identifier)
        email = user.email if user else identifier.lower()  # failure counters follow the account, however named
        refused = abuse.check_login(email, ip, request.data.get("altcha"))  # auth plan A3: waits, check, blocks
        if refused:
            return Response(refused[1], status=refused[0])
        if user and sec.is_locked(user):
            minutes = max(1, round((user.locked_until - timezone.now()).total_seconds() / 60))
            return Response({"detail": f"Too many failed attempts. Try again in {minutes} minute"
                                       f"{'s' if minutes > 1 else ''}, or reset your password.", "code": "locked"},
                            status=423)
        if user and user.is_active and user.has_usable_password():
            password_ok = user.check_password(password)  # also upgrades an old PBKDF2 hash to Argon2id
        else:
            sec.spend_password_time(password)  # auth plan A1: same reply time whether or not the email exists
            password_ok = False
        if not password_ok:
            abuse.login_failed(email, ip, user, request)
            if user:
                audit(request, user, "Sign-in failed", "Wrong password")
            return Response({"detail": BAD_LOGIN}, status=401)
        sec.register_success(user)
        _after_password_sign_in(request, user, password)  # auth plan A6
        if user.role == User.Role.ADMIN and not sec.admin_network_ok(request):  # phase P7
            audit(request, user, "Sign-in refused", "Administrator account used outside the allowed networks")
            return Response({"detail": sec.ADMIN_NETWORK_MESSAGE, "code": "admin_network"}, status=403)
        if sec.has_second_factor(user):
            # failure counters are cleared only after the second step too: a stolen password must not reset them
            return Response({"mfaRequired": True, "mfaTicket": sec.mfa_ticket(user), "methods": sec.methods(user),
                             "phone": sec.mask_phone(user.phone) if sec.staff_sms_ok(user) else None,
                             "email": sec.mask_email(user.email) if sec.staff_email_ok(user) else None})
        abuse.login_ok(email, ip)
        audit(request, user, "Signed in")
        return signed_in(request, user, UserSession.Level.PASSWORD)


@extend_schema(tags=["auth"])
class MfaLoginView(CsrfProtectedMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "login"

    @extend_schema(summary="Second step: the 6-digit code from the authenticator app", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user = sec.read_mfa_ticket(str(request.data.get("mfaTicket", "")))
        if user is None:
            return Response({"detail": "This sign-in has expired. Please enter your password again."}, status=400)
        ip = client_ip(request) or "-"
        refused = abuse.check_login(user.email, ip, request.data.get("altcha"))
        if refused:
            return Response(refused[1], status=refused[0])
        if sec.is_locked(user):
            return Response({"detail": "Too many failed attempts. Try again later.", "code": "locked"}, status=423)
        if str(request.data.get("recoveryCode", "")).strip():  # auth plan A4: lost phone
            return self.with_recovery_code(request, user, ip)
        if str(request.data.get("smsCode", "")).strip():  # OTP sent to the registered mobile
            if not sec.staff_sms_accept(user, request.data.get("smsCode")):
                abuse.login_failed(user.email, ip, user, request)
                audit(request, user, "Sign-in failed", "Wrong SMS code (the password was right)")
                return Response({"detail": "That code is not right, or it has expired."}, status=400)
            abuse.login_ok(user.email, ip)
            sec.register_success(user)
            if not user.phone_verified:
                user.phone_verified = True
                user.save(update_fields=["phone_verified"])
            audit(request, user, "Signed in", "With SMS code to the registered mobile")
            return signed_in(request, user, UserSession.Level.TWO_STEP)
        if not sec.totp_accept(user, request.data.get("code")):
            abuse.login_failed(user.email, ip, user, request)
            audit(request, user, "Sign-in failed", "Wrong two-step code (the password was right)")
            return Response({"detail": "That code is not right. Check the time on your phone and try again."},
                            status=400)
        abuse.login_ok(user.email, ip)
        sec.register_success(user)
        audit(request, user, "Signed in", "With two-step code")
        return signed_in(request, user, UserSession.Level.TWO_STEP)

    @staticmethod
    def with_recovery_code(request, user, ip):
        """One recovery code = one sign-in. Every other session ends, the user and the administrators are told."""
        if not sec.use_recovery_code(user, request.data.get("recoveryCode")):
            abuse.login_failed(user.email, ip, user, request)
            audit(request, user, "Sign-in failed", "Wrong or used recovery code (the password was right)")
            return Response({"detail": "That recovery code is not right, or it was already used."}, status=400)
        abuse.login_ok(user.email, ip)
        sec.register_success(user)
        left = sec.recovery_codes_left(user)
        audit(request, user, "Signed in", f"With a recovery code ({left} left)")
        metrics.count_event("recovery_code_used")
        notices.email_user(user, "recovery_code_used", "CivicPulse: a recovery code was used",
                           f"Someone signed in to your account with a recovery code. {left} codes are left. "
                           "Set up your passkey or authenticator app again, and make new recovery codes.")
        notices.tell_admins("Recovery code used", f"{user.full_name or user.email} signed in with a recovery code.")
        response = signed_in(request, user, UserSession.Level.TWO_STEP, recoveryCodeUsed=True, recoveryCodesLeft=left)
        sessions.end_all(user, "recovery code used", keep=request._request.cp_session)
        return response


@extend_schema(tags=["auth"])
class CaptchaView(APIView):
    """A new captcha for the public forms (picture + text question)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "captcha"

    @extend_schema(summary="A new captcha (image as a data URL, and a text question)", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response({**captcha.create(), "required": settings.CAPTCHA_REQUIRED},
                        headers={"Cache-Control": "no-store"})


@extend_schema(tags=["auth"])
class StaffSmsCodeView(CsrfProtectedMixin, APIView):
    """Second step of staff sign-in: send a 6-digit code to the registered mobile, or to the official email."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "otp"

    @extend_schema(summary="Send the sign-in code to my registered mobile or email (after the password step)",
                   request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user = sec.read_mfa_ticket(str(request.data.get("mfaTicket", "")))
        if user is None:
            return Response({"detail": "This sign-in has expired. Please enter your password again."}, status=400)
        return send_staff_code(request, user, request.data.get("channel"))


def send_staff_code(request, user, channel):
    """Shared by sign-in and by confirming a sensitive action: a staff code by SMS (default) or email."""
    from apps.notifications.channels import real_email_to
    from apps.notifications.outbox import send_email_code, send_otp

    by_email = channel == "email"
    if by_email and not sec.staff_email_ok(user):
        return Response({"detail": "No official email address is registered for this account."}, status=400)
    if not by_email and not sec.staff_sms_ok(user):
        return Response({"detail": "No mobile number is registered for this account. Ask your administrator."},
                        status=400)
    target = user.email if by_email else user.phone
    ip = client_ip(request) or "-"
    refused = abuse.check_otp(target, ip, request.data.get("altcha"))
    if refused:
        return Response(refused[1], status=refused[0])
    code = sec.staff_sms_code(user, ip)
    try:
        if by_email:
            send_email_code(user.email, code, user, minutes=int(sec.STAFF_SMS_TTL.total_seconds() // 60))
        else:
            send_otp(user.phone, code, user.language)
    except RuntimeError as exc:
        log.error("staff %s code not sent: %s", "email" if by_email else "SMS", exc)
        return Response({"detail": ("Email could not be sent right now. " if by_email else
                                    "Text messages are not available right now. ") +
                         "Use another way to confirm, or try again later."}, status=503)
    abuse.otp_sent(target, ip)
    body = {"sent": True, "channel": "email" if by_email else "sms",
            "expiresIn": int(sec.STAFF_SMS_TTL.total_seconds())}
    if by_email:
        body["email"] = sec.mask_email(user.email)
        shown = not real_email_to(user.email)
    else:
        body["phone"] = sec.mask_phone(user.phone)
        shown = not real_sms(user.phone)
    if not is_production() and shown:
        body["devCode"] = code  # development and demo only: the message did not really go out
    return Response(body)


@extend_schema(tags=["auth"])
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="The signed-in user", responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @extend_schema(summary="Update my name or language", request=OpenApiTypes.OBJECT, responses=UserSerializer)
    def patch(self, request):
        user = request.user
        if "name" in request.data:
            name = str(request.data["name"]).strip()[:120]
            if not name:
                return Response({"name": ["Please enter your name."]}, status=400)
            user.full_name = name
        if "language" in request.data:
            if request.data["language"] not in ("en", "te"):
                return Response({"language": ["Choose en or te."]}, status=400)
            user.language = request.data["language"]
        user.save(update_fields=["full_name", "language"])
        return Response(UserSerializer(user).data)


# ================================================================== passwords
@extend_schema(tags=["auth"])
class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Change my password (signs out every other device)", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user, new = request.user, str(request.data.get("new", ""))
        if user.has_usable_password() and not user.check_password(str(request.data.get("current", ""))):
            return Response({"current": ["Your current password is not right."]}, status=400)
        if user.check_password(new):
            return Response({"new": ["Choose a password different from the current one."]}, status=400)
        problem = password_problems(new, user)
        if problem:
            return Response({"new": [problem]}, status=400)
        user.set_password(new)
        user.must_change_password = False
        user.tokens_valid_after = timezone.now()
        user.save()
        audit(request, user, "Password changed")
        notices.email_user(user, "password_changed", "CivicPulse: your password was changed",
                           "The password of your CivicPulse account was changed, and every other device was "
                           "signed out.")
        sessions.end_all(user, "password changed")
        return signed_in(request, user, level_of(user))  # this browser stays signed in with a new session


@extend_schema(tags=["auth"])
class PasswordResetRequestView(CsrfProtectedMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "password_reset"

    @extend_schema(summary="Email a password reset link (the answer is the same whether or not the email exists)",
                   request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        captcha.check(request)
        email = str(request.data.get("email", "")).strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).exclude(role=User.Role.CITIZEN).first()
        if user:
            issue_link(request, user, OneTimeCode.Purpose.RESET)
            audit(request, user, "Password reset requested")
        return Response({"detail": "If that email belongs to a CivicPulse account, a reset link is on its way. "
                                   "It is valid for 1 hour."})


@extend_schema(tags=["auth"])
class PasswordSetView(CsrfProtectedMixin, APIView):
    """Used by both the account setup link (new staff) and the password reset link."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "password_reset"

    @extend_schema(summary="Check a setup or reset link", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        code = find_link(request.query_params.get("token"))
        if code is None:
            return Response({"valid": False, "detail": "This link has expired or was already used. "
                                                       "Ask your administrator for a new one."}, status=400)
        return Response({"valid": True, "purpose": code.purpose, "email": code.user.email, "name": code.user.full_name})

    @extend_schema(summary="Choose a password with a setup or reset link", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        with transaction.atomic():
            code = find_link(request.data.get("token"))
            if code is None:
                return Response({"detail": "This link has expired or was already used."}, status=400)
            user, password = code.user, str(request.data.get("password", ""))
            problem = password_problems(password, user)
            if problem:
                return Response({"password": [problem]}, status=400)
            user.set_password(password)
            user.must_change_password = False
            user.tokens_valid_after = timezone.now()
            user.failed_logins, user.locked_until = 0, None
            user.save()
            code.used_at = timezone.now()
            code.save(update_fields=["used_at"])
        abuse.unlock(user.email)
        if code.purpose == OneTimeCode.Purpose.RESET:
            notices.email_user(user, "password_reset", "CivicPulse: your password was reset",
                               "Your password was set with a reset link, and every device was signed out.")
        audit(request, user, "Password set", "Account setup link" if code.purpose == "setup" else "Reset link")
        return Response({"detail": "Your password is set. You can sign in now.", "email": user.email})


# ================================================================== two-step sign-in (TOTP)
@extend_schema(tags=["auth"])
class MfaSetupView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Start two-step sign-in: secret, otpauth link and QR code", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        user = request.user
        if user.totp_enabled:
            return Response({"enabled": True, "required": user.role in settings.MFA_REQUIRED_ROLES})
        if not user.totp_secret:
            user.totp_secret, user.totp_last_step = sec.new_totp_secret(), 0
            user.save(update_fields=["totp_secret", "totp_last_step"])
        uri = sec.totp_uri(user.totp_secret, user.email)
        return Response({"enabled": False, "required": user.role in settings.MFA_REQUIRED_ROLES,
                         "secret": user.totp_secret, "uri": uri, "qrSvg": sec.qr_svg(uri)})

    @extend_schema(summary="Confirm with a code from the app and switch two-step sign-in on",
                   request=OpenApiTypes.OBJECT, responses=UserSerializer)
    def post(self, request):
        user = request.user
        from .stepup import require_recent_sign_in

        require_recent_sign_in(request)  # auth plan A5
        if not user.totp_secret or not sec.totp_accept(user, request.data.get("code")):
            return Response({"code": ["That code is not right. Codes change every 30 seconds; try the current one."]},
                            status=400)
        user.totp_enabled = True
        user.save(update_fields=["totp_enabled"])
        audit(request, user, "Two-step sign-in switched on")
        notices.email_user(user, "totp_on", "CivicPulse: authenticator app set up",
                           "Your account now asks for a code from your authenticator app when you sign in.")
        return Response(UserSerializer(user).data)

    @extend_schema(summary="Switch two-step sign-in off (not allowed for roles that require it)",
                   request=OpenApiTypes.OBJECT, responses=UserSerializer)
    def delete(self, request):
        user = request.user
        if user.role in settings.MFA_REQUIRED_ROLES and not user.passkeys.exists():
            return Response({"detail": "Two-step sign-in is required for your role. Add a passkey first if you "
                                       "want to stop using the authenticator app."}, status=400)
        if not sec.totp_accept(user, request.data.get("code")):
            return Response({"code": ["Enter a current code from your app to switch it off."]}, status=400)
        user.totp_enabled, user.totp_secret, user.totp_last_step = False, "", 0
        user.save(update_fields=["totp_enabled", "totp_secret", "totp_last_step"])
        audit(request, user, "Two-step sign-in switched off")
        notices.email_user(user, "totp_off", "CivicPulse: authenticator app removed",
                           "Your account no longer asks for a code from an authenticator app.")
        return Response(UserSerializer(user).data)


# ================================================================== signing out
@extend_schema(tags=["auth"])
class LogoutView(CsrfProtectedMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="Sign out this browser (machine clients: also send the refresh token to revoke it)",
                   request=OpenApiTypes.OBJECT, responses={204: None})
    def post(self, request):
        sessions.end_current(request, "signed out")
        if request.data.get("refresh"):
            try:
                RefreshToken(str(request.data["refresh"])).blacklist()
            except (TokenError, AttributeError):
                pass  # already expired or blacklisted: nothing to do
        return Response(status=204)


@extend_schema(tags=["auth"])
class LogoutAllView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Sign out of every device", request=None, responses={204: None})
    def post(self, request):
        sign_out_everywhere(request.user)
        sessions.end_current(request, "signed out everywhere")
        audit(request, request.user, "Signed out of all devices")
        return Response(status=204)


def sign_out_everywhere(user, reason="signed out everywhere"):
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    user.tokens_valid_after = timezone.now()
    user.save(update_fields=["tokens_valid_after"])
    sessions.end_all(user, reason)
    for token in OutstandingToken.objects.filter(user=user, expires_at__gt=timezone.now()):
        BlacklistedToken.objects.get_or_create(token=token)


@extend_schema(tags=["auth"])
class SessionView(APIView):
    """Auth plan A2: who is signed in on this browser (user null when no one), and when the session times out.
    Always answers 200 and makes sure the CSRF cookie exists, so the website calls it when it starts."""

    permission_classes = [AllowAny]

    @extend_schema(summary="The current browser session (and the CSRF cookie)", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        get_token(request._request)
        session = getattr(request._request, "cp_session", None)
        if not request.user.is_authenticated:
            return Response({"user": None, "session": None})
        return Response({"user": UserSerializer(request.user).data,
                         "session": sessions.info(session) if session is not None else None})


# ================================================================== refreshing (auth plan A1)
ROTATED_KEY = "civicpulse:rotated-refresh:{}"
REUSE_GRACE_S = 30  # two tabs refreshing at the same moment send the same token: not an attack
SESSION_ENDED = {"detail": "Your session has ended. Please sign in again.", "code": "token_not_valid"}


@extend_schema(tags=["auth"])
class RefreshView(APIView):
    """Swap a refresh token for a new access + refresh pair (the old refresh token stops working).

    Unlike the stock view it also:
      * re-checks the account: deactivated, signed out everywhere, password changed, admin outside allowed networks;
      * stops at an absolute limit (REFRESH_ABSOLUTE_DAYS after the real sign-in), however often it is refreshed;
      * notices a stolen token: if a refresh token that was already swapped is sent again (by the thief or by the
        owner, whoever comes second), every session of that user is ended and the event is audited.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "refresh"

    @extend_schema(summary="New access token (and a new refresh token) for a valid refresh token",
                   request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        raw = str(request.data.get("refresh", ""))
        try:
            old = RefreshToken(raw)  # checks signature, expiry and the blacklist
        except TokenError:
            self._check_reuse(raw, request)
            return Response(SESSION_ENDED, status=401)

        user = User.objects.filter(pk=old.get("user_id")).first()
        problem = self._problem(user, old, request)
        if problem:
            old.blacklist()
            if user and problem != SESSION_ENDED:
                audit(request, user, "Session refresh refused", problem["detail"])
            return Response(problem, status=problem.pop("status", 401))

        old.blacklist()
        cache.set(ROTATED_KEY.format(old["jti"]), timezone.now().timestamp(), int(old.lifetime.total_seconds()))
        new = RefreshToken.for_user(user)
        new["role"] = user.role
        new["auth_time"] = old.get("auth_time", old.get("iat"))
        return Response({"access": str(new.access_token), "refresh": str(new)})

    @staticmethod
    def _problem(user, token, request):
        if user is None or not user.is_active:
            return SESSION_ENDED
        issued = token.get("iat")
        if user.tokens_valid_after and issued and issued < int(user.tokens_valid_after.timestamp()):
            return SESSION_ENDED  # signed out everywhere, password changed or deactivated since this sign-in
        auth_time = token.get("auth_time", issued) or 0
        if timezone.now().timestamp() - auth_time > settings.REFRESH_ABSOLUTE_DAYS * 86400:
            return {"detail": "For your security, please sign in again.", "code": "session_too_old"}
        if user.role == User.Role.ADMIN and not sec.admin_network_ok(request):
            return {"detail": sec.ADMIN_NETWORK_MESSAGE, "code": "admin_network", "status": 403}
        return None

    @staticmethod
    def _check_reuse(raw, request):
        """A token that was swapped more than REUSE_GRACE_S ago is being used again: treat it as stolen."""
        from rest_framework_simplejwt.tokens import UntypedToken

        try:
            token = UntypedToken(raw)  # signature and expiry only (not the blacklist)
        except TokenError:
            return
        if token.get("token_type") != "refresh":
            return
        rotated_at = cache.get(ROTATED_KEY.format(token.get("jti")))
        if rotated_at is None or timezone.now().timestamp() - rotated_at < REUSE_GRACE_S:
            return  # signed out normally, or a second tab refreshing at the same moment
        user = User.objects.filter(pk=token.get("user_id")).first()
        if user is None:
            return
        sign_out_everywhere(user)
        log.warning("refresh token reused after rotation: all sessions of user %s ended", user.pk)
        audit(request, user, "Possible stolen session",
              "A replaced sign-in token was used again; signed out of all devices")


# ================================================================== citizens: mobile number + SMS code
@extend_schema(tags=["auth"])
class OtpRequestView(CsrfProtectedMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "otp"

    @extend_schema(summary="Send a 6-digit sign-in code to an Indian mobile number", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        phone = sec.normalize_phone(request.data.get("phone"))
        if phone is None:
            return Response({"phone": ["Enter a 10-digit Indian mobile number."]}, status=400)
        ip = client_ip(request) or "-"
        captcha.check(request)
        refused = abuse.check_otp(phone, ip, request.data.get("altcha"))  # auth plan A3: SMS abuse limits
        if refused:
            return Response(refused[1], status=refused[0])
        recent = OneTimeCode.objects.filter(purpose=OneTimeCode.Purpose.SMS_LOGIN, phone=phone,
                                            created_at__gte=timezone.now() - OTP_WINDOW).count()
        if recent >= OTP_PER_PHONE:
            return Response({"detail": "Too many codes sent to this number. Please wait 15 minutes."}, status=429)
        code = sec.new_sms_code()
        OneTimeCode.objects.filter(purpose=OneTimeCode.Purpose.SMS_LOGIN, phone=phone,
                                   used_at__isnull=True).update(used_at=timezone.now())  # only the newest code works
        entry = OneTimeCode.objects.create(purpose=OneTimeCode.Purpose.SMS_LOGIN, phone=phone,
                                           secret_hash=sec.digest(code), expires_at=timezone.now() + OTP_TTL,
                                           ip=client_ip(request))
        known = User.objects.filter(phone=phone).values_list("language", flat=True).first()
        language = request.data.get("language") if request.data.get("language") in ("en", "te") else known or "en"
        try:
            from apps.notifications.outbox import send_otp

            send_otp(phone, code, language)
        except RuntimeError as exc:
            log.error("SMS not sent: %s", exc)
            return Response({"detail": "Text messages are not available right now. Please try again later."},
                            status=503)
        abuse.otp_sent(phone, ip)
        email_copy(phone, code)
        body = {"sent": True, "phone": sec.mask_phone(phone), "expiresIn": int(OTP_TTL.total_seconds())}
        if not is_production() and not real_sms(phone):
            body["devCode"] = code  # development only: no SMS gateway yet, so show the code on screen
        response = Response(body)
        # auth plan A3: the code works only in the browser that asked for it (a code read out over the phone to a
        # caller, or forwarded, is useless elsewhere)
        response.set_cookie(OTP_COOKIE, signing.dumps({"i": entry.pk}, salt=OTP_COOKIE),
                            max_age=int(OTP_TTL.total_seconds()), secure=settings.AUTH_COOKIE_SECURE, httponly=True,
                            samesite="Lax", path="/api/auth/")
        return response


def email_copy(phone, code):
    """Citizens who confirmed an email get the same sign-in code there too (free and real, unlike demo SMS).
    The answer to the request does not say so, so it reveals nothing about the account."""
    from .models import CitizenProfile

    profile = CitizenProfile.objects.filter(user__phone=phone, user__role=User.Role.CITIZEN, user__is_active=True,
                                            email_verified_at__isnull=False).select_related("user").first()
    if profile is None or not profile.email:
        return
    try:
        from apps.notifications.outbox import send_email_code

        send_email_code(profile.email, code, profile.user, minutes=int(OTP_TTL.total_seconds() // 60))
    except RuntimeError as exc:
        log.warning("sign-in code email not sent: %s", exc)


@extend_schema(tags=["auth"])
class OtpVerifyView(CsrfProtectedMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "otp"

    @extend_schema(summary="Sign in (or create a citizen account) with the SMS code", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        from . import citizens

        phone = sec.normalize_phone(request.data.get("phone"))
        mode = request.data.get("mode")  # "register", "login", or absent (older apps: create when new)
        details = None
        if mode == "register":  # check the form before the code is used up
            details, errors = citizens.validate(request.data.get("profile") or {})
            if errors:
                return Response({"profile": errors}, status=400)
            if not request.data.get("acceptPrivacy"):
                return Response({"detail": "Please read and accept the privacy notice to register."}, status=400)
        entry = OneTimeCode.objects.filter(purpose=OneTimeCode.Purpose.SMS_LOGIN, phone=phone or "-",
                                           used_at__isnull=True, expires_at__gt=timezone.now()).first()
        if entry is None:
            return Response({"detail": "This code has expired. Ask for a new one."}, status=400)
        if settings.OTP_BIND_DEVICE and not same_browser(request, entry):
            entry.attempts += 1
            if entry.attempts >= OTP_ATTEMPTS:
                entry.used_at = timezone.now()
            entry.save(update_fields=["attempts", "used_at"])
            abuse.metrics.count_event("otp_fail")
            return Response({"detail": "Enter the code on the same phone and browser that asked for it.",
                             "code": "otp_other_device"}, status=400)
        entry.attempts += 1
        if entry.secret_hash != sec.digest(str(request.data.get("code", "")).strip()):
            if entry.attempts >= OTP_ATTEMPTS:
                entry.used_at = timezone.now()
            entry.save(update_fields=["attempts", "used_at"])
            abuse.metrics.count_event("otp_fail")
            left = OTP_ATTEMPTS - entry.attempts
            return Response({"detail": f"That code is not right. {left} attempt{'s' if left != 1 else ''} left."
                             if left else "Too many wrong codes. Ask for a new one."}, status=400)
        entry.used_at = timezone.now()
        entry.save(update_fields=["attempts", "used_at"])
        user = User.objects.filter(role=User.Role.CITIZEN, phone=phone).first()
        if mode == "register" and user is not None and not citizens.profile_required(user):
            return Response({"detail": "This mobile number is already registered. Please sign in instead.",
                             "code": "already_registered"}, status=409)
        if mode == "login" and user is None:  # said only after the code proved the number is theirs
            return Response({"detail": "There is no account for this mobile number yet. Please register first.",
                             "code": "not_registered"}, status=404)
        created = user is None
        if created:
            user = User.objects.create_user(email=sec.citizen_email_for(phone), password=None, full_name="",
                                            role=User.Role.CITIZEN, phone=phone, phone_verified=True)
        elif not user.is_active:
            return Response({"detail": "This account is switched off. Contact the municipality."}, status=403)
        elif not user.phone_verified:
            user.phone_verified = True
            user.save(update_fields=["phone_verified"])
        audit(request, user, "Citizen account created" if created else "Signed in", "With SMS code")
        if request.data.get("acceptPrivacy"):  # the sign-in form asks for consent before sending the code (P7)
            from apps.privacy.services import accept

            accept(request, user, str(request.data["acceptPrivacy"]))
        if details is not None:
            citizens.save(user, details)
            audit(request, user, "Citizen registered", "Mobile number confirmed by SMS code")
        return signed_in(request, user, UserSession.Level.SMS, isNew=created or not user.full_name,
                         profileRequired=citizens.profile_required(user))
