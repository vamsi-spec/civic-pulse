from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import User


class UserSerializer(serializers.ModelSerializer):
    """The signed-in user as the frontend needs it (name, role, department, wards)."""

    name = serializers.CharField(source="full_name")
    initials = serializers.SerializerMethodField()
    wards = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "name", "initials", "role", "phone", "department", "wards", "staff_code",
                  "language", "mustChangePassword", "mfaEnabled", "mfaSetupRequired", "phoneVerified",
                  "privacyRequired", "privacyVersion", "mfaDueBy", "secondSteps", "profileRequired"]

    mustChangePassword = serializers.BooleanField(source="must_change_password", read_only=True)
    mfaEnabled = serializers.BooleanField(source="totp_enabled", read_only=True)
    mfaSetupRequired = serializers.SerializerMethodField()
    phoneVerified = serializers.BooleanField(source="phone_verified", read_only=True)
    privacyRequired = serializers.SerializerMethodField()
    privacyVersion = serializers.CharField(source="privacy_version", read_only=True)

    def get_privacyRequired(self, obj):
        from apps.privacy.services import privacy_required
        from django.conf import settings

        return bool(settings.PRIVACY_CONSENT_REQUIRED and privacy_required(obj))

    def get_mfaSetupRequired(self, obj):
        from .security import needs_mfa_setup

        return needs_mfa_setup(obj)

    mfaDueBy = serializers.SerializerMethodField()
    profileRequired = serializers.SerializerMethodField()

    def get_profileRequired(self, obj):
        from .citizens import profile_required

        return profile_required(obj)

    secondSteps = serializers.SerializerMethodField()

    def get_mfaDueBy(self, obj):
        """Auth plan A4: the date by which this staff member must set up a second step (grace period)."""
        from .security import mfa_due_by

        due = mfa_due_by(obj)
        return due.isoformat() if due else None

    def get_secondSteps(self, obj):
        if obj.role == "citizen":
            return None
        return {"authenticatorApp": obj.totp_enabled, "passkeys": obj.passkeys.count(),
                "recoveryCodesLeft": obj.recovery_codes.filter(used_at__isnull=True).count()}

    def get_initials(self, obj):
        parts = [p for p in obj.full_name.replace(".", " ").split() if p[:1].isalpha()]
        letters = [p[0] for p in parts if len(p) > 1] or [p[0] for p in parts]
        return "".join(letters[-2:]).upper() or ("C" if obj.role == "citizen" else obj.email[:2].upper())

    def get_wards(self, obj):
        return sorted(w.number for w in obj.wards.all())


class LoginSerializer(TokenObtainPairSerializer):
    """Email + password → access and refresh tokens, plus the user's profile."""

    def validate(self, attrs):
        attrs[self.username_field] = attrs[self.username_field].strip().lower()
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role  # handy for debugging; permissions always re-read the database
        return token
