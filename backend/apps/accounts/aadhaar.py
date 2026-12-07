"""
Optional Aadhaar verification through DigiLocker (the government's approved route), for citizens.

Why DigiLocker and not an Aadhaar field: only agencies authorised by UIDAI may collect Aadhaar numbers or do e-KYC,
numbers must not be stored outside an Aadhaar Data Vault, and a government service may not make Aadhaar compulsory.
So CivicPulse never asks for the number. The citizen signs in to DigiLocker (OAuth 2.0 with PKCE), agrees to share,
and CivicPulse keeps only: that the check succeeded, when, whether the name matches, and the last 4 digits if
DigiLocker sends them.

Switched on only when GVMC has DigiLocker partner credentials (DIGILOCKER_CLIENT_ID / _SECRET / _REDIRECT_URI).
The endpoint addresses are settings, because DigiLocker publishes them to partners; check them against the
partner documentation when onboarding.

    GET  /api/auth/aadhaar/             is it available, is my account verified
    POST /api/auth/aadhaar/start/       -> {redirectUrl} (to DigiLocker)
    GET  /api/auth/aadhaar/callback/    DigiLocker sends the browser back here; we redirect to the account page
"""

import base64
import hashlib
import json
import logging
import re
import secrets
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponseRedirect
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CitizenProfile, User

log = logging.getLogger("civicpulse.security")
STATE_KEY = "civicpulse:digilocker:{}"
STATE_S = 600


def enabled():
    s = settings
    return bool(s.DIGILOCKER_CLIENT_ID and s.DIGILOCKER_CLIENT_SECRET and s.DIGILOCKER_REDIRECT_URI)


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def start_url(user):
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    cache.set(STATE_KEY.format(state), {"user": user.pk, "verifier": verifier}, STATE_S)
    query = urllib.parse.urlencode({
        "response_type": "code", "client_id": settings.DIGILOCKER_CLIENT_ID,
        "redirect_uri": settings.DIGILOCKER_REDIRECT_URI, "state": state,
        "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()), "code_challenge_method": "S256"})
    return f"{settings.DIGILOCKER_AUTHORIZE_URL}?{query}"


def _post_form(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def _get_json(url, token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def _same_name(a, b):
    def norm(x):
        return sorted(w for w in re.sub(r"[^a-z ]", " ", str(x or "").lower()).split() if len(w) > 1)

    return bool(norm(a)) and norm(a) == norm(b)


def finish(state, code):
    """Exchange the code, read the DigiLocker profile, record the result. Returns (user, ok, message)."""
    data = cache.get(STATE_KEY.format(state or "-"))
    cache.delete(STATE_KEY.format(state or "-"))
    if not data:
        return None, False, "expired"
    user = User.objects.filter(pk=data["user"], is_active=True).first()
    if user is None or not code:
        return user, False, "cancelled"
    try:
        token = _post_form(settings.DIGILOCKER_TOKEN_URL, {
            "grant_type": "authorization_code", "code": code, "client_id": settings.DIGILOCKER_CLIENT_ID,
            "client_secret": settings.DIGILOCKER_CLIENT_SECRET, "redirect_uri": settings.DIGILOCKER_REDIRECT_URI,
            "code_verifier": data["verifier"]})
        info = _get_json(settings.DIGILOCKER_USER_URL, token["access_token"])
    except Exception as exc:
        log.warning("DigiLocker verification failed: %s", exc.__class__.__name__)
        return user, False, "failed"
    if str(info.get("eaadhaar", "")).upper() not in ("Y", "YES", "TRUE", "1"):
        return user, False, "no-aadhaar"  # the DigiLocker account is not linked to Aadhaar
    profile, _ = CitizenProfile.objects.get_or_create(user=user)
    digits = re.sub(r"\D", "", str(info.get("aadhaar") or info.get("masked_aadhaar") or ""))
    profile.aadhaar_verified_at = timezone.now()
    profile.aadhaar_last4 = digits[-4:] if len(digits) >= 4 else ""
    profile.aadhaar_name_matches = _same_name(info.get("name"), user.full_name)
    profile.save(update_fields=["aadhaar_verified_at", "aadhaar_last4", "aadhaar_name_matches"])
    return user, True, "ok"


@extend_schema(tags=["auth"])
class AadhaarView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Is Aadhaar verification available, and is my account verified",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        p = CitizenProfile.objects.filter(user=request.user).first()
        return Response({"enabled": enabled(), "verified": bool(p and p.aadhaar_verified_at),
                         "verifiedAt": p.aadhaar_verified_at.isoformat() if p and p.aadhaar_verified_at else None,
                         "masked": f"XXXX XXXX {p.aadhaar_last4}" if p and p.aadhaar_last4 else None,
                         "nameMatches": p.aadhaar_name_matches if p else None})


@extend_schema(tags=["auth"])
class AadhaarStartView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Start Aadhaar verification with DigiLocker", request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        if request.user.role != User.Role.CITIZEN:
            return Response({"detail": "Aadhaar verification is for citizens."}, status=400)
        if not enabled():
            return Response({"detail": "Aadhaar verification is not available yet."}, status=503)
        return Response({"redirectUrl": start_url(request.user)})


@extend_schema(tags=["auth"])
class AadhaarCallbackView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="DigiLocker sends the browser back here", responses={302: None})
    def get(self, request):
        user, ok, result = finish(request.query_params.get("state"), request.query_params.get("code"))
        if user is not None:
            from .auth_views import audit

            audit(request, user, "Aadhaar verified" if ok else "Aadhaar verification failed",
                  "Through DigiLocker" if ok else result)
        return HttpResponseRedirect(f"{settings.FRONTEND_URL.rstrip('/')}/app/account?aadhaar={result}")
