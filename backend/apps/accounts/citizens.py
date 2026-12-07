"""
Citizen registration and profile (government-portal style).

Register:  name, gender, address, locality, pincode, ward, optional email, language, consent to the privacy notice;
           the mobile number is proved with an SMS code before the account is created (one account per number).
Sign in:   mobile number + SMS code (+ captcha before the code is sent).
Profile:   citizens who signed up before this existed are asked to complete it (403 "profile_required" outside the
           account pages, like the privacy notice). Email is optional and confirmed with a 6-digit code by email.
Aadhaar:   optional, only through DigiLocker (aadhaar.py); never typed into CivicPulse and never stored.

Only what is needed to handle complaints is asked (DPDP Act s.6: purpose limitation): no date of birth, no ID numbers.

    GET/PUT /api/auth/profile/              my registration details (+ ward list for the form)
    POST    /api/auth/profile/email/        send a code to {email}
    POST    /api/auth/profile/email/verify/ {code}
"""

import re
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import client_ip

from . import notices
from . import security as sec
from .models import CitizenProfile, OneTimeCode, User

EMAIL_CODE_TTL = timedelta(minutes=15)
EMAIL_CODE_ATTEMPTS = 5
NAME_OK = re.compile(r"^[A-Za-zఀ-౿ .'-]{2,120}$")  # English or Telugu letters, spaces, dots
PINCODE_OK = re.compile(r"^[1-9]\d{5}$")


def required():
    return getattr(settings, "CITIZEN_PROFILE_REQUIRED", True)


def profile_required(user):
    """True while a citizen has not completed the registration details."""
    if getattr(user, "role", None) != "citizen" or not required():
        return False
    p = getattr(user, "citizen_profile", None) if _has_profile(user) else None
    return not (user.full_name and p and p.gender and p.address and p.pincode)


def _has_profile(user):
    try:
        user.citizen_profile  # noqa: B018 - raises if missing
        return True
    except CitizenProfile.DoesNotExist:
        return False


def validate(data, *, partial=False):
    """Clean the registration fields. Returns (clean, errors)."""
    from apps.geo.models import Ward

    clean, errors = {}, {}

    def field(name):
        return name in data or not partial

    if field("name"):
        name = re.sub(r"\s+", " ", str(data.get("name", "")).strip())
        if not NAME_OK.match(name):
            errors["name"] = ["Enter your full name (letters only)."]
        clean["name"] = name
    if field("gender"):
        gender = str(data.get("gender", ""))
        if gender not in CitizenProfile.Gender.values:
            errors["gender"] = ["Choose one of the options."]
        clean["gender"] = gender
    if field("address"):
        address = str(data.get("address", "")).strip()
        if not 5 <= len(address) <= 300:
            errors["address"] = ["Enter your house number and street (5 to 300 characters)."]
        clean["address"] = address
    if "locality" in data:
        clean["locality"] = str(data.get("locality", "")).strip()[:120]
    if field("pincode"):
        pincode = re.sub(r"\s", "", str(data.get("pincode", "")))
        if not PINCODE_OK.match(pincode):
            errors["pincode"] = ["Enter the 6-digit PIN code."]
        clean["pincode"] = pincode
    if "ward" in data and data.get("ward") not in (None, ""):
        try:
            clean["ward"] = Ward.objects.get(number=int(data["ward"]))
        except (ValueError, TypeError, Ward.DoesNotExist):
            errors["ward"] = ["Choose your ward from the list."]
    elif "ward" in data:
        clean["ward"] = None
    if "email" in data:
        email = str(data.get("email") or "").strip().lower()
        if email:
            try:
                validate_email(email)
            except ValidationError:
                errors["email"] = ["Enter a valid email address, or leave it empty."]
        clean["email"] = email
    if "language" in data:
        if data["language"] not in ("en", "te"):
            errors["language"] = ["Choose English or Telugu."]
        clean["language"] = data["language"]
    return clean, errors


def save(user, clean):
    profile = user.citizen_profile if _has_profile(user) else CitizenProfile(user=user)
    if "name" in clean:
        user.full_name = clean["name"]
    if "language" in clean:
        user.language = clean["language"]
    user.save(update_fields=["full_name", "language"])
    for f in ("gender", "address", "locality", "pincode", "ward"):
        if f in clean:
            setattr(profile, f, clean[f])
    if "email" in clean and clean["email"] != profile.email:
        profile.email, profile.email_verified_at = clean["email"], None  # a new address must be confirmed again
    profile.save()
    return profile


def profile_dict(user):
    from django.conf import settings as s

    p = user.citizen_profile if _has_profile(user) else None
    return {
        "name": user.full_name, "phone": user.phone, "language": user.language,
        "gender": p.gender if p else "", "address": p.address if p else "", "locality": p.locality if p else "",
        "pincode": p.pincode if p else "", "ward": p.ward_id if p else None,
        "email": p.email if p else "", "emailVerified": bool(p and p.email_verified_at),
        "aadhaar": {"enabled": bool(s.DIGILOCKER_CLIENT_ID), "verified": bool(p and p.aadhaar_verified_at),
                    "verifiedAt": p.aadhaar_verified_at.isoformat() if p and p.aadhaar_verified_at else None,
                    "masked": f"XXXX XXXX {p.aadhaar_last4}" if p and p.aadhaar_last4 else None},
        "complete": not profile_required(user),
    }


def wards():
    from apps.geo.models import Ward

    return [{"number": w.number, "name": w.name} for w in Ward.objects.order_by("number").only("number", "name")]


@extend_schema(tags=["auth"])
class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="My registration details (citizens), with the ward list", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        if request.user.role != User.Role.CITIZEN:
            return Response({"detail": "Only citizens have a registration profile."}, status=400)
        return Response(profile_dict(request.user) | {"wards": wards(), "genders": [
            {"value": v, "label": label} for v, label in CitizenProfile.Gender.choices]})

    @extend_schema(summary="Complete or change my registration details", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def put(self, request):
        user = request.user
        if user.role != User.Role.CITIZEN:
            return Response({"detail": "Only citizens have a registration profile."}, status=400)
        clean, errors = validate(request.data, partial=not profile_required(user))
        if errors:
            return Response(errors, status=400)
        save(user, clean)
        from .auth_views import audit

        audit(request, user, "Profile updated", ", ".join(sorted(clean)) or "no change")
        return Response(profile_dict(user))


@extend_schema(tags=["auth"])
class EmailCodeView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "otp"

    @extend_schema(summary="Send a 6-digit code to confirm my email address", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user = request.user
        if user.role != User.Role.CITIZEN:
            return Response({"detail": "Staff email addresses are set by the administrator."}, status=400)
        clean, errors = validate({"email": request.data.get("email", "")}, partial=True)
        if errors or not clean.get("email"):
            return Response(errors or {"email": ["Enter your email address."]}, status=400)
        profile = save(user, clean)
        code = sec.new_sms_code()
        OneTimeCode.objects.filter(purpose=OneTimeCode.Purpose.EMAIL_VERIFY, user=user, used_at__isnull=True) \
            .update(used_at=timezone.now())
        OneTimeCode.objects.create(purpose=OneTimeCode.Purpose.EMAIL_VERIFY, user=user, secret_hash=sec.digest(code),
                                   expires_at=timezone.now() + EMAIL_CODE_TTL, ip=client_ip(request))
        sent = _send_email_code(user, profile.email, code)
        body = {"sent": sent, "email": profile.email, "expiresIn": int(EMAIL_CODE_TTL.total_seconds())}
        from apps.core.modes import is_production

        if not is_production():
            body["devCode"] = code  # development and demo only, like the SMS code
        return Response(body)


@extend_schema(tags=["auth"])
class EmailVerifyView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "otp"

    @extend_schema(summary="Confirm my email address with the code", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        user = request.user
        entry = OneTimeCode.objects.filter(purpose=OneTimeCode.Purpose.EMAIL_VERIFY, user=user, used_at__isnull=True,
                                           expires_at__gt=timezone.now()).first()
        if entry is None:
            return Response({"detail": "This code has expired. Ask for a new one."}, status=400)
        entry.attempts += 1
        if entry.secret_hash != sec.digest(str(request.data.get("code", "")).strip()):
            if entry.attempts >= EMAIL_CODE_ATTEMPTS:
                entry.used_at = timezone.now()
            entry.save(update_fields=["attempts", "used_at"])
            return Response({"detail": "That code is not right."}, status=400)
        entry.used_at = timezone.now()
        entry.save(update_fields=["attempts", "used_at"])
        profile = user.citizen_profile
        profile.email_verified_at = timezone.now()
        profile.save(update_fields=["email_verified_at"])
        return Response(profile_dict(user))


def _send_email_code(user, email, code):
    """The email goes straight to the outbox (not through notices.email_user, which uses the account email)."""
    import time

    try:
        from apps.notifications.outbox import queue_email

        queue_email(to=email, subject="CivicPulse: your email confirmation code", template="email_verify",
                    body=f"Your CivicPulse code is {code}. It is valid for 15 minutes.\n\nIf you did not ask for it, "
                         f"ignore this email.\n\n{notices.FOOTER.strip()}",
                    user=user, event_key=f"emailcode:{user.pk}:{time.time_ns()}")
        return True
    except Exception:
        return False
