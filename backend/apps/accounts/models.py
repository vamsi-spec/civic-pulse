from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    """Users log in with their email address instead of a username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("role", User.Role.ADMIN)
        if not extra["is_staff"] or not extra["is_superuser"]:
            raise ValueError("Superuser must have is_staff=True and is_superuser=True")
        return self._create_user(email, password, **extra)


class User(AbstractUser):
    """A CivicPulse user. Role decides which screens and API actions are allowed."""

    class Role(models.TextChoices):
        CITIZEN = "citizen", "Citizen"
        OFFICER = "officer", "Ward officer"
        FIELD = "field", "Field staff"
        REVIEWER = "reviewer", "Reviewer"
        COMMISSIONER = "commissioner", "Commissioner"
        ADMIN = "admin", "Administrator"

    username = None
    first_name = None
    last_name = None
    email = models.EmailField("email address", unique=True)
    full_name = models.CharField(max_length=120)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CITIZEN, db_index=True)
    phone = models.CharField(max_length=15, blank=True)
    staff_code = models.CharField(max_length=10, blank=True, help_text="Employee code from the demo data, e.g. U001")
    department = models.ForeignKey(
        "core.Department", null=True, blank=True, on_delete=models.SET_NULL, related_name="staff",
        help_text="Field staff and reviewers belong to one department.",
    )
    wards = models.ManyToManyField(
        "geo.Ward", blank=True, related_name="officers", help_text="Wards an officer covers."
    )
    # account security (production phase P2)
    must_change_password = models.BooleanField(default=False, help_text="Ask for a new password at the next sign-in.")
    totp_secret = models.CharField(max_length=64, blank=True)
    totp_enabled = models.BooleanField(default=False)
    totp_last_step = models.BigIntegerField(
        default=0, help_text="Last 30-second step whose code was accepted (no reuse).")
    # auth plan A6
    password_checked_at = models.DateTimeField(null=True, blank=True, help_text="Last breached-password check.")
    dormant_warned_at = models.DateTimeField(null=True, blank=True)
    is_break_glass = models.BooleanField(default=False, help_text="Sealed emergency administrator account.")
    failed_logins = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    tokens_valid_after = models.DateTimeField(
        null=True, blank=True, help_text="Sign-in tokens issued before this are refused (sign out everywhere).")
    phone_verified = models.BooleanField(default=False)
    language = models.CharField(max_length=5, choices=[("en", "English"), ("te", "Telugu")], default="en")
    # DPDP Act consent (production phase P7): which privacy notice the person accepted, and when
    privacy_version = models.CharField(max_length=20, blank=True,
                                       help_text="Version of the privacy notice the person accepted")
    privacy_accepted_at = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = UserManager()

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    def save(self, *args, **kwargs):
        # one format for every mobile number (+91XXXXXXXXXX), so staff can sign in with it and lookups match
        if self.phone:
            from .security import normalize_phone

            self.phone = normalize_phone(self.phone) or self.phone
        super().save(*args, **kwargs)

    @property
    def is_staff_role(self):
        return self.role != self.Role.CITIZEN

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.full_name.split(" ")[0] if self.full_name else self.email


class OneTimeCode(models.Model):
    """A single-use secret: an SMS sign-in code, or an account setup / password reset link. Stored hashed."""

    class Purpose(models.TextChoices):
        SMS_LOGIN = "sms_login", "SMS sign-in code"
        SETUP = "setup", "Account setup link"
        RESET = "reset", "Password reset link"
        EMAIL_VERIFY = "email_verify", "Email address check"

    purpose = models.CharField(max_length=20, choices=Purpose.choices, db_index=True)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name="one_time_codes")
    phone = models.CharField(max_length=15, blank=True, db_index=True)
    secret_hash = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["purpose", "phone", "created_at"], name="accounts_on_purpose_8f1c2e_idx")]

    def __str__(self):
        return f"{self.get_purpose_display()} ({self.created_at:%Y-%m-%d %H:%M})"


class UserSession(models.Model):
    """A signed-in browser (auth plan A2). The cookie holds a random key; only its SHA-256 hash is stored here, so
    a copy of the database cannot be used to sign in. Ended sessions are kept for the audit trail."""

    class Level(models.TextChoices):
        PASSWORD = "password", "Password"
        TWO_STEP = "two_step", "Password + second step"
        SMS = "sms", "SMS code"

    key_hash = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    role_at_issue = models.CharField(max_length=20)
    auth_level = models.CharField(max_length=10, choices=Level.choices)
    created_at = models.DateTimeField(db_index=True)
    last_seen_at = models.DateTimeField()
    reauth_at = models.DateTimeField(help_text="Last time the user proved who they are (sign-in or step-up).")
    idle_expires_at = models.DateTimeField()
    absolute_expires_at = models.DateTimeField()
    user_agent = models.CharField(max_length=300, blank=True)
    device = models.CharField(max_length=80, blank=True)
    ip_first = models.GenericIPAddressField(null=True, blank=True)
    ip_last = models.GenericIPAddressField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True, db_index=True)
    revoked_reason = models.CharField(max_length=60, blank=True)

    class Meta:
        ordering = ["-last_seen_at"]
        indexes = [models.Index(fields=["user", "revoked_at"], name="accounts_session_user_idx")]

    def __str__(self):
        return f"{self.user} on {self.device or 'unknown device'} ({self.created_at:%Y-%m-%d %H:%M})"


class Passkey(models.Model):
    """A passkey (WebAuthn credential) used as the second step (auth plan A4): fingerprint or face on the phone,
    Windows Hello, or a security key. Resists phishing: it only works on CivicPulse's own address."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="passkeys")
    credential_id = models.CharField(max_length=400, unique=True)  # base64url
    public_key = models.BinaryField()
    sign_count = models.BigIntegerField(default=0)
    name = models.CharField(max_length=60)
    transports = models.JSONField(default=list, blank=True)
    backed_up = models.BooleanField(default=False)  # synced passkey (e.g. Google Password Manager) or device-bound
    created_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.name} ({self.user})"


class RecoveryCode(models.Model):
    """Single-use codes for a lost phone (auth plan A4). Shown once; stored as keyed hashes."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="recovery_codes")
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["user", "used_at"], name="accounts_recovery_user_idx")]


class AdminApproval(models.Model):
    """Four-eyes rule (auth plan A4): the riskiest administrator actions need a second administrator."""

    class Action(models.TextChoices):
        RESET_FACTORS = "reset_factors", "Reset an administrator's or commissioner's second step"
        MAKE_ADMIN = "make_admin", "Give someone the administrator role"

    action = models.CharField(max_length=20, choices=Action.choices)
    target = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    payload = models.JSONField(default=dict, blank=True)
    requested_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")
    requested_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    decided_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    approved = models.BooleanField(null=True)

    class Meta:
        ordering = ["-requested_at"]


class CitizenProfile(models.Model):
    """What a citizen gives when registering (government-portal style). Mobile number and name are on the User.
    Aadhaar is never stored: only that it was checked through DigiLocker, when, and its last four digits."""

    class Gender(models.TextChoices):
        FEMALE = "female", "Female"
        MALE = "male", "Male"
        TRANSGENDER = "transgender", "Transgender"
        NOT_SAID = "not_said", "Prefer not to say"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="citizen_profile")
    gender = models.CharField(max_length=12, choices=Gender.choices)
    address = models.CharField(max_length=300)
    locality = models.CharField(max_length=120, blank=True)
    pincode = models.CharField(max_length=6)
    ward = models.ForeignKey("geo.Ward", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    email = models.EmailField(blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    aadhaar_verified_at = models.DateTimeField(null=True, blank=True)
    aadhaar_last4 = models.CharField(max_length=4, blank=True)
    aadhaar_name_matches = models.BooleanField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user}"
