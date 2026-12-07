"""
Auth plan A5: confirming who you are again (step-up), and the list of devices you are signed in on.

    GET    /api/auth/reauth/            how this account can confirm (password, passkey, totp, sms)
    POST   /api/auth/reauth/options/    {method: passkey|sms} -> WebAuthn options, or an SMS code is sent
    POST   /api/auth/reauth/            staff: {password, code | credential | recoveryCode}; citizens: {smsCode}
    GET    /api/auth/sessions/          my signed-in devices
    DELETE /api/auth/sessions/<id>/     sign one of them out
    GET    /api/users/<code>/sessions/  (admin) a staff member's devices
    POST   /api/users/<code>/sign-out/  (admin) sign a staff member out everywhere
"""

from datetime import timedelta

from apps.core.audit import client_ip, record
from apps.core.modes import is_production
from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import metrics
from apps.notifications.channels import real_sms

from . import abuse, passkeys, sessions
from . import security as sec
from .auth_views import OTP_ATTEMPTS, OTP_TTL, audit, email_copy, send_staff_code, sign_out_everywhere
from .models import OneTimeCode, User, UserSession
from .permissions import IsAdmin
from .stepup import methods_for, require_recent_sign_in


def _session(request):
    return request.auth if isinstance(request.auth, UserSession) else None


def session_dict(s, current=None):
    return {"id": s.id, "device": s.device or "Unknown device", "createdAt": s.created_at.isoformat(),
            "lastSeenAt": s.last_seen_at.isoformat(), "ip": s.ip_last, "level": s.auth_level,
            "current": bool(current and s.pk == current.pk),
            "expiresAt": sessions.expires_at(s).isoformat()}


@extend_schema(tags=["auth"])
class ReauthView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="How I can confirm it is me", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        s = _session(request)
        until = s.reauth_at + timedelta(minutes=settings.REAUTH_MINUTES) if s else None
        return Response({"methods": methods_for(request.user), "needsSecondStep": sec.has_second_factor(request.user),
                         "confirmedUntil": until.isoformat() if until and until > timezone.now() else None})

    @extend_schema(summary="Confirm it is me (refreshes the step-up window of this session)",
                   request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        s, user = _session(request), request.user
        if s is None:
            return Response({"detail": "Confirming works for browser sessions only."}, status=400)
        ip = client_ip(request) or "-"
        refused = abuse.check_login(user.email, ip, request.data.get("altcha"))
        if refused:
            return Response(refused[1], status=refused[0])
        problem = self._citizen(request, user) if user.role == User.Role.CITIZEN else self._staff(request, user)
        if problem:
            abuse.login_failed(user.email, ip, user, request)
            audit(request, user, "Confirmation failed", problem)
            return Response({"detail": problem}, status=400)
        abuse.login_ok(user.email, ip)
        s.reauth_at = timezone.now()
        UserSession.objects.filter(pk=s.pk).update(reauth_at=s.reauth_at)
        metrics.count_event("reauth")
        audit(request, user, "Identity confirmed", "Before a sensitive action")
        return Response({"confirmedUntil": (s.reauth_at + timedelta(minutes=settings.REAUTH_MINUTES)).isoformat()})

    @staticmethod
    def _staff(request, user):
        if not user.check_password(str(request.data.get("password", ""))):
            return "Your password is not right."
        if not sec.has_second_factor(user):
            return None
        if request.data.get("credential"):
            try:
                passkeys.authenticate(user, request.data["credential"])
                return None
            except passkeys.PasskeyError as exc:
                return str(exc)
        if request.data.get("recoveryCode"):
            return None if sec.use_recovery_code(user, request.data["recoveryCode"]) else \
                "That recovery code is not right, or it was already used."
        if request.data.get("smsCode"):
            return None if sec.staff_sms_accept(user, request.data["smsCode"]) else "That SMS code is not right."
        return None if sec.totp_accept(user, request.data.get("code")) else \
            "Also confirm with your passkey or the code from your authenticator app."

    @staticmethod
    def _citizen(request, user):
        entry = OneTimeCode.objects.filter(purpose=OneTimeCode.Purpose.SMS_LOGIN, phone=user.phone or "-",
                                           used_at__isnull=True, expires_at__gt=timezone.now()).first()
        if entry is None:
            return "This code has expired. Ask for a new one."
        entry.attempts += 1
        if entry.secret_hash != sec.digest(str(request.data.get("smsCode", "")).strip()):
            if entry.attempts >= OTP_ATTEMPTS:
                entry.used_at = timezone.now()
            entry.save(update_fields=["attempts", "used_at"])
            return "That code is not right."
        entry.used_at = timezone.now()
        entry.save(update_fields=["attempts", "used_at"])
        return None


@extend_schema(tags=["auth"])
class ReauthOptionsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Start confirming: passkey options, or send a code (SMS, or email for staff)",
                   request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user = request.user
        if request.data.get("method") == "passkey":
            try:
                return Response(passkeys.authentication_options(user))
            except passkeys.PasskeyError as exc:
                return Response({"detail": str(exc)}, status=400)
        ip = client_ip(request) or "-"
        if user.role != User.Role.CITIZEN:  # staff: a code to the registered mobile or the official email
            return send_staff_code(request, user, request.data.get("method"))
        if not user.phone:
            return Response({"detail": "No mobile number on this account."}, status=400)
        refused = abuse.check_otp(user.phone, ip, request.data.get("altcha"))
        if refused:
            return Response(refused[1], status=refused[0])
        code = sec.new_sms_code()
        OneTimeCode.objects.filter(purpose=OneTimeCode.Purpose.SMS_LOGIN, phone=user.phone,
                                   used_at__isnull=True).update(used_at=timezone.now())
        OneTimeCode.objects.create(purpose=OneTimeCode.Purpose.SMS_LOGIN, phone=user.phone, user=user,
                                   secret_hash=sec.digest(code), expires_at=timezone.now() + OTP_TTL, ip=ip)
        try:
            from apps.notifications.outbox import send_otp

            send_otp(user.phone, code, user.language)
        except RuntimeError:
            return Response({"detail": "Text messages are not available right now. Please try again later."},
                            status=503)
        abuse.otp_sent(user.phone, ip)
        email_copy(user.phone, code)
        body = {"sent": True, "phone": sec.mask_phone(user.phone)}
        if not is_production() and not real_sms(user.phone):
            body["devCode"] = code
        return Response(body)


@extend_schema(tags=["auth"])
class MySessionsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Devices I am signed in on", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        current = _session(request)
        qs = UserSession.objects.filter(user=request.user, revoked_at__isnull=True,
                                        absolute_expires_at__gt=timezone.now(), idle_expires_at__gt=timezone.now())
        return Response([session_dict(s, current) for s in qs])


@extend_schema(tags=["auth"])
class MySessionDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Sign one of my devices out", request=None, responses={204: None})
    def delete(self, request, pk):
        s = UserSession.objects.filter(user=request.user, pk=pk, revoked_at__isnull=True).first()
        if s is None:
            return Response({"detail": "That device is already signed out."}, status=404)
        sessions.end(s, "signed out from another device")
        current = _session(request)
        if current and current.pk == s.pk:
            request._request.cp_clear_cookie = True
        metrics.count_event("session_revoked")
        audit(request, request.user, "Device signed out", s.device)
        return Response(status=204)


@extend_schema(tags=["admin"])
class StaffSessionsView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="A staff member's signed-in devices (admin)", responses=OpenApiTypes.OBJECT)
    def get(self, request, staff_code):
        user = User.objects.exclude(role=User.Role.CITIZEN).filter(staff_code__iexact=staff_code).first()
        if user is None:
            return Response({"detail": f"No staff account {staff_code}."}, status=404)
        qs = UserSession.objects.filter(user=user, revoked_at__isnull=True, absolute_expires_at__gt=timezone.now(),
                                        idle_expires_at__gt=timezone.now())
        return Response([session_dict(s) for s in qs])


@extend_schema(tags=["admin"])
class StaffSignOutView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Sign a staff member out of every device (admin)", request=None, responses={204: None})
    def post(self, request, staff_code):
        require_recent_sign_in(request)
        user = User.objects.exclude(role=User.Role.CITIZEN).filter(staff_code__iexact=staff_code).first()
        if user is None:
            return Response({"detail": f"No staff account {staff_code}."}, status=404)
        sign_out_everywhere(user, "signed out by an administrator")
        record(request, "User signed out everywhere", "User", user.staff_code, user.full_name)
        return Response(status=204)
