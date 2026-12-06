"""
Second steps (auth plan A4): passkeys and recovery codes, and signing in with them after the password.

    GET    /api/auth/passkeys/                my passkeys
    POST   /api/auth/passkeys/options/        start adding one (WebAuthn creation options)
    POST   /api/auth/passkeys/                finish adding it {credential, name}
    DELETE /api/auth/passkeys/<id>/           remove one (not the last second step of a role that needs one)
    GET    /api/auth/recovery-codes/          how many are left
    POST   /api/auth/recovery-codes/          make 10 new ones (the old ones stop working); shown once
    POST   /api/auth/login/passkey/options/   second step of sign-in: {mfaTicket} -> WebAuthn request options
    POST   /api/auth/login/passkey/           {mfaTicket, credential} -> signed in
A recovery code is used on the normal second-step endpoint: POST /api/auth/login/mfa/ {mfaTicket, recoveryCode}.
"""

from apps.core.audit import client_ip
from django.conf import settings
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import abuse, notices, passkeys
from . import security as sec
from .auth_views import audit, signed_in
from .authentication import CsrfProtectedMixin
from .models import Passkey, UserSession
from .stepup import require_recent_sign_in


def passkey_dict(p):
    return {"id": p.id, "name": p.name, "createdAt": p.created_at.isoformat(), "synced": p.backed_up,
            "lastUsedAt": p.last_used_at.isoformat() if p.last_used_at else None}


def keeps_a_second_step(user, *, passkey=None, totp=False):
    """False if removing this would leave a role that needs a second step without one."""
    if user.role not in settings.MFA_REQUIRED_ROLES:
        return True
    still_totp = user.totp_enabled and not totp
    other_passkeys = user.passkeys.exclude(pk=passkey.pk if passkey else None).exists()
    return still_totp or other_passkeys


@extend_schema(tags=["auth"])
class PasskeyListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="My passkeys", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response({"passkeys": [passkey_dict(p) for p in request.user.passkeys.all()],
                         "rpId": passkeys.rp_id()})

    @extend_schema(summary="Finish adding a passkey", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user = request.user
        try:
            p = passkeys.register(user, request.data.get("credential"), request.data.get("name"))
        except passkeys.PasskeyError as exc:
            return Response({"detail": str(exc)}, status=400)
        audit(request, user, "Passkey added", p.name)
        notices.email_user(user, "passkey_added", "CivicPulse: a passkey was added to your account",
                           f'A passkey called "{p.name}" can now be used to sign in to your account.')
        return Response(passkey_dict(p), status=201)


@extend_schema(tags=["auth"])
class PasskeyOptionsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Start adding a passkey (WebAuthn creation options)", request=None,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        return Response(passkeys.registration_options(request.user))


@extend_schema(tags=["auth"])
class PasskeyDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Remove one of my passkeys", request=None, responses={204: None})
    def delete(self, request, pk):
        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        user = request.user
        p = Passkey.objects.filter(user=user, pk=pk).first()
        if p is None:
            return Response({"detail": "No such passkey."}, status=404)
        if not keeps_a_second_step(user, passkey=p):
            return Response({"detail": "Your role needs a second step. Add another passkey or the authenticator "
                                       "app before removing this one."}, status=400)
        p.delete()
        audit(request, user, "Passkey removed", p.name)
        notices.email_user(user, "passkey_removed", "CivicPulse: a passkey was removed from your account",
                           f'The passkey "{p.name}" can no longer be used to sign in.')
        return Response(status=204)


@extend_schema(tags=["auth"])
class RecoveryCodesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="How many recovery codes I have left", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response({"left": sec.recovery_codes_left(request.user)})

    @extend_schema(summary="Make 10 new recovery codes (shown once; the old ones stop working)", request=None,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user = request.user
        if not sec.has_second_factor(user):
            return Response({"detail": "Set up a passkey or the authenticator app first."}, status=400)
        require_recent_sign_in(request)  # auth plan A5: confirm identity first

        codes = sec.new_recovery_codes(user)
        audit(request, user, "Recovery codes created")
        notices.email_user(user, "recovery_codes", "CivicPulse: new recovery codes",
                           "New recovery codes were made for your account. Codes made earlier no longer work.")
        return Response({"codes": codes, "left": len(codes)})


def _ticket_user(request):
    return sec.read_mfa_ticket(str(request.data.get("mfaTicket", "")))


@extend_schema(tags=["auth"])
class PasskeyLoginOptionsView(CsrfProtectedMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "login"

    @extend_schema(summary="Second step with a passkey: WebAuthn request options", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user = _ticket_user(request)
        if user is None:
            return Response({"detail": "This sign-in has expired. Please enter your password again."}, status=400)
        try:
            return Response(passkeys.authentication_options(user))
        except passkeys.PasskeyError as exc:
            return Response({"detail": str(exc)}, status=400)


@extend_schema(tags=["auth"])
class PasskeyLoginView(CsrfProtectedMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "login"

    @extend_schema(summary="Second step with a passkey: check the signature and sign in", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user = _ticket_user(request)
        if user is None:
            return Response({"detail": "This sign-in has expired. Please enter your password again."}, status=400)
        ip = client_ip(request) or "-"
        refused = abuse.check_login(user.email, ip, request.data.get("altcha"))
        if refused:
            return Response(refused[1], status=refused[0])
        if sec.is_locked(user):
            return Response({"detail": "Too many failed attempts. Try again later.", "code": "locked"}, status=423)
        try:
            p = passkeys.authenticate(user, request.data.get("credential"))
        except passkeys.PasskeyError as exc:
            abuse.login_failed(user.email, ip, user, request)
            audit(request, user, "Sign-in failed", "Passkey not accepted (the password was right)")
            return Response({"detail": str(exc)}, status=400)
        abuse.login_ok(user.email, ip)
        sec.register_success(user)
        audit(request, user, "Signed in", f"With passkey {p.name}")
        return signed_in(request, user, UserSession.Level.TWO_STEP)
