"""
Settings shared by every environment. Values that differ between laptops or servers
come from environment variables (see .env.example in the project root).
"""

import json
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env_list(name, default=""):
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "insecure-dev-only-key")
# Key rotation (docs/runbooks/rotate-secrets.md): old keys, comma-separated, still accepted for signed values and
# recovery codes until they are removed. Keep an old key here for at least 30 days after a rotation.
SECRET_KEY_FALLBACKS = [k.strip() for k in os.environ.get("DJANGO_SECRET_KEY_FALLBACKS", "").split(",") if k.strip()]
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

# ---------------------------------------------------------------- applications
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "corsheaders",
    "rest_framework_simplejwt.token_blacklist",  # signing out: refresh tokens can be revoked
]
# One app per area of the system (see BACKEND_PLAN.md). Most are empty until their phase.
LOCAL_APPS = [
    "apps.accounts",
    "apps.core",
    "apps.geo",
    "apps.complaints",
    "apps.ingestion",
    "apps.intelligence",
    "apps.forecasting",
    "apps.simulation",
    "apps.analytics",
    "apps.dataset",
    "apps.notifications",
    "apps.privacy",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "apps.core.middleware.RequestLogMiddleware",  # phase P8: request id, request log, metrics
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.AdminNetworkMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.sessions.SessionCookieMiddleware",  # auth plan A2: writes/deletes the session cookie
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "civicpulse.urls"
WSGI_APPLICATION = "civicpulse.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ---------------------------------------------------------------- database
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "civicpulse"),
        "USER": os.environ.get("POSTGRES_USER", "civicpulse"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}

# ---------------------------------------------------------------- users
# Custom user model, defined before the first migration (Django recommends this).
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": int(os.environ.get("PASSWORD_MIN_LENGTH", "12"))}},  # auth plan A1
    {"NAME": "apps.accounts.validators.MaximumLengthValidator"},
    {"NAME": "apps.accounts.validators.BreachedPasswordValidator"},  # auth plan A6
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------- locale
LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------- files
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"  # dataset exports, trained models, load-test reports (and photos without S3_BUCKET)

# ---------------------------------------------------------------- photo storage (production phase P6)
# With S3_BUCKET: complaint and evidence photos go to private S3-compatible storage (MinIO or a cloud bucket in
# India) and the API hands out signed links that expire after an hour. Without it: the local media folder.
S3_BUCKET = os.environ.get("S3_BUCKET", "")
S3_PUBLIC_ENDPOINT = os.environ.get("S3_PUBLIC_ENDPOINT", "")
if S3_BUCKET:
    AWS_STORAGE_BUCKET_NAME = S3_BUCKET
    AWS_S3_ENDPOINT_URL = os.environ.get("S3_ENDPOINT", "") or None
    AWS_ACCESS_KEY_ID = os.environ.get("S3_ACCESS_KEY", "")
    AWS_SECRET_ACCESS_KEY = os.environ.get("S3_SECRET_KEY", "")
    AWS_S3_REGION_NAME = os.environ.get("S3_REGION", "ap-south-1")
    AWS_S3_SIGNATURE_VERSION = "s3v4"
    AWS_S3_ADDRESSING_STYLE = "path"
    AWS_QUERYSTRING_EXPIRE = int(os.environ.get("S3_LINK_SECONDS", "3600"))
    STORAGES = {
        "default": {"BACKEND": "apps.core.storage.PrivateMediaStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
# Demo JSON files from the frontend, mounted read-only by docker-compose (used by seed_demo in B1)
DEMO_DATA_DIR = Path(os.environ.get("DEMO_DATA_DIR", "/demo-data"))
# Trained forecasting models (joblib files); git-ignored
ML_MODELS_DIR = Path(os.environ.get("ML_MODELS_DIR", BASE_DIR / "ml_models"))

# The demo data is frozen at this moment; "today" for ages and overdue checks in demo mode.
DEMO_REFERENCE_DATE = os.environ.get("DEMO_REFERENCE_DATE", "2026-11-07T12:30:00.000Z")
# Server clock starts at the reference date when seed_demo runs (see apps/core/clock.py). 0 = real time.
# demo: synthetic data and demo tools; production: real data only, demo tools switched off (apps/core/modes.py)
APP_MODE = os.environ.get("APP_MODE", "demo").strip().lower()
if APP_MODE not in ("demo", "production"):
    raise ValueError("APP_MODE must be 'demo' or 'production'")
DEMO_CLOCK = APP_MODE == "demo" and os.environ.get("DEMO_CLOCK", "1") == "1"
# Editable city master data (wards, departments, categories, staff): python manage.py import_master_data
MASTER_DATA_DIR = Path(os.environ.get("MASTER_DATA_DIR", BASE_DIR / "master_data"))
# Password given to demo accounts and to staff accounts created from the Users page (change for real use)
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "Demo@1234")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------- API
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.CivicSessionAuthentication",  # website: cookie session + CSRF (auth plan A2)
        "apps.accounts.authentication.CivicJWTAuthentication",  # machine clients: Bearer JWT (AUTH_ACCEPT_BEARER)
        "rest_framework.authentication.SessionAuthentication",  # lets the browsable API work after admin login
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.FlexiblePagination",
    "PAGE_SIZE": 25,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # views opt in with throttle_scope; login is limited to slow down password guessing
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.environ.get("ANON_RATE", "60/min"),
        "login": os.environ.get("LOGIN_RATE", "20/min"),
        "complaint_create": os.environ.get("COMPLAINT_RATE", "30/hour"),
        "classify": os.environ.get("CLASSIFY_RATE", "60/min"),
        "otp": os.environ.get("OTP_RATE", "10/hour"),
        "password_reset": os.environ.get("PASSWORD_RESET_RATE", "10/hour"),
        "refresh": os.environ.get("REFRESH_RATE", "120/min"),
        "captcha": os.environ.get("CAPTCHA_RATE", "60/min"),  # auth plan A1 (offices share one address)
    },
}

# Auth plan A1: Argon2id for new and changed passwords; older PBKDF2 hashes still work and are upgraded to
# Argon2id the next time the user signs in. (Images built before A1 lack argon2-cffi: PBKDF2 stays first then.)
try:
    import argon2  # noqa: F401

    PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher",
                        "django.contrib.auth.hashers.PBKDF2PasswordHasher",
                        "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
                        "django.contrib.auth.hashers.ScryptPasswordHasher"]
except ImportError:
    pass

# However often a session is refreshed, sign in again after this many days (auth plan A1)
REFRESH_ABSOLUTE_DAYS = int(os.environ.get("REFRESH_ABSOLUTE_DAYS", "30"))

SIMPLE_JWT = {
    # short-lived access tokens in production; each refresh hands out a new refresh token and revokes the old one
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.environ.get("ACCESS_TOKEN_MINUTES",
                                                                  "15" if APP_MODE == "production" else "60"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.environ.get("REFRESH_TOKEN_DAYS", "7"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# ---------------------------------------------------------------- account security (production phase P2)
LOGIN_MAX_FAILURES = int(os.environ.get("LOGIN_MAX_FAILURES", "5"))
LOGIN_LOCK_MINUTES = int(os.environ.get("LOGIN_LOCK_MINUTES", "15"))
# roles that must use two-step sign-in (authenticator app); none in the demo
MFA_REQUIRED_ROLES = tuple(r for r in os.environ.get(
    "MFA_REQUIRED_ROLES", "admin,commissioner" if APP_MODE == "production" else "").split(",") if r)
# ward officers only see complaints in their own wards (the demo officer shows the whole city)
OFFICER_WARD_SCOPING = os.environ.get("OFFICER_WARD_SCOPING", "1" if APP_MODE == "production" else "0") == "1"
SMS_BACKEND = os.environ.get("SMS_BACKEND", "console")  # console = log only; msg91 or fast2sms send them
# MSG91 Flow API (phase P4). Template IDs come from DLT registration:
#   SMS_TEMPLATE_IDS={"received": {"en": "65f…", "te": "65f…"}, "otp": {"en": "…"}, …}
MSG91_URL = os.environ.get("MSG91_URL", "https://control.msg91.com/api/v5/flow")
MSG91_AUTH_KEY = os.environ.get("MSG91_AUTH_KEY", "")
SMS_TEMPLATE_IDS = json.loads(os.environ.get("SMS_TEMPLATE_IDS") or "{}")
# Fast2SMS OTP route: real sign-in codes for the project demo, no DLT registration of our own (SMS_BACKEND=fast2sms)
FAST2SMS_URL = os.environ.get("FAST2SMS_URL", "https://www.fast2sms.com/dev/bulkV2")
FAST2SMS_API_KEY = os.environ.get("FAST2SMS_API_KEY", "")
# Testing a real gateway: only these numbers (comma list) get real texts; others stay in the log with the code on
# screen. Empty = every number (production).
SMS_REAL_NUMBERS = tuple(n.strip() for n in os.environ.get("SMS_REAL_NUMBERS", "").split(",") if n.strip())
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173")  # used in setup and reset links

# ---- second step for staff (auth plan A4)
# Days each role has to set up a passkey or authenticator app, counted from MFA_POLICY_START (or the account's
# creation, if later). Until then a banner asks; after it only the account pages work.
MFA_GRACE_DAYS = {"admin": 0, "commissioner": 0, "officer": 7, "reviewer": 7, "field": 30}
MFA_POLICY_START = os.environ.get("MFA_POLICY_START", "2026-12-07")  # set to the day the rule is switched on
# Passkeys: the site's host name and address(es) as browsers see them (default: from FRONTEND_URL)
WEBAUTHN_RP_ID = os.environ.get("WEBAUTHN_RP_ID", "")
WEBAUTHN_ORIGINS = env_list("WEBAUTHN_ORIGINS")
# Two administrators for: resetting an administrator's or commissioner's second step, making someone an administrator
ADMIN_FOUR_EYES = os.environ.get("ADMIN_FOUR_EYES", "1" if APP_MODE == "production" else "0") == "1"
# Auth plan A5: sensitive actions (exports, staff changes, passkeys, settings) need a sign-in or confirmation
# at most this many minutes old
REAUTH_MINUTES = int(os.environ.get("REAUTH_MINUTES", "10"))

# ---- account lifecycle (auth plan A6)
# Breached passwords: online (Have I Been Pwned, k-anonymity), offline (BREACHED_PASSWORDS_FILE), both, or off
BREACHED_PASSWORD_CHECK = os.environ.get("BREACHED_PASSWORD_CHECK", "both" if APP_MODE == "production" else "off")
BREACHED_PASSWORDS_FILE = os.environ.get("BREACHED_PASSWORDS_FILE", "")
BREACHED_PASSWORD_TIMEOUT = float(os.environ.get("BREACHED_PASSWORD_TIMEOUT", "2"))
BREACHED_RECHECK_DAYS = int(os.environ.get("BREACHED_RECHECK_DAYS", "30"))  # existing passwords, at sign-in
# Staff not signed in for this many days are switched off (warned this many days before)
DORMANT_DAYS = int(os.environ.get("DORMANT_DAYS", "90"))
DORMANT_WARN_DAYS = int(os.environ.get("DORMANT_WARN_DAYS", "7"))
# Ended sign-in sessions are kept this long (with the device and address), then deleted
SESSION_LOG_DAYS = int(os.environ.get("SESSION_LOG_DAYS", "180"))

# ---- government-style sign-in
# Visible captcha on sign-in, SMS code requests, registration and password reset
CAPTCHA_REQUIRED = os.environ.get("CAPTCHA_REQUIRED", "1") == "1"
# Citizens complete the registration details (name, gender, address, PIN code, ward) before using the app
CITIZEN_PROFILE_REQUIRED = os.environ.get("CITIZEN_PROFILE_REQUIRED", "1") == "1"
# Staff with a registered mobile get a 6-digit sign-in code by SMS as their second step
STAFF_SMS_OTP = os.environ.get("STAFF_SMS_OTP", "1") == "1"
# Staff can also get their second-step code by email (free and real with Gmail SMTP, while SMS is demo only)
STAFF_EMAIL_OTP = os.environ.get("STAFF_EMAIL_OTP", "1") == "1"
# Optional Aadhaar verification through DigiLocker (empty = off). Endpoints: check DigiLocker's partner documentation.
DIGILOCKER_CLIENT_ID = os.environ.get("DIGILOCKER_CLIENT_ID", "")
DIGILOCKER_CLIENT_SECRET = os.environ.get("DIGILOCKER_CLIENT_SECRET", "")
DIGILOCKER_REDIRECT_URI = os.environ.get("DIGILOCKER_REDIRECT_URI", "")
DIGILOCKER_AUTHORIZE_URL = os.environ.get(
    "DIGILOCKER_AUTHORIZE_URL", "https://digilocker.meripehchaan.gov.in/public/oauth2/1/authorize")
DIGILOCKER_TOKEN_URL = os.environ.get(
    "DIGILOCKER_TOKEN_URL", "https://digilocker.meripehchaan.gov.in/public/oauth2/1/token")
DIGILOCKER_USER_URL = os.environ.get(
    "DIGILOCKER_USER_URL", "https://digilocker.meripehchaan.gov.in/public/oauth2/1/user")
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "1") == "1"
# Testing with a real mail server: only these addresses (or @domains), comma list, get real emails; the rest are
# logged and sign-in codes are shown on screen. Empty = every address (production).
EMAIL_REAL_ADDRESSES = tuple(a.strip() for a in os.environ.get("EMAIL_REAL_ADDRESSES", "").split(",") if a.strip())
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "CivicPulse <no-reply@civicpulse.local>")

SPECTACULAR_SETTINGS = {
    "TITLE": "CivicPulse API",
    "DESCRIPTION": "Municipal Grievance Intelligence & Preventive Decision-Support System (ANITS final year project).",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# ---------------------------------------------------------------- security (production phase P7)
# Administrator accounts and /admin/ only from these networks, e.g. "10.20.0.0/16,203.0.113.7" (empty = anywhere)
ADMIN_ALLOWED_NETWORKS = tuple(env_list("ADMIN_ALLOWED_NETWORKS", ""))
# Virus scan of uploads with ClamAV (clamd). Without CLAMAV_HOST uploads are not scanned.
CLAMAV_HOST = os.environ.get("CLAMAV_HOST", "")
CLAMAV_PORT = int(os.environ.get("CLAMAV_PORT", "3310"))
CLAMAV_REQUIRED = os.environ.get("CLAMAV_REQUIRED", "1" if CLAMAV_HOST else "0") == "1"

# ---------------------------------------------------------------- personal data (DPDP Act 2023 / Rules 2025, phase P7)
PRIVACY_NOTICE_VERSION = "2026-12-05"  # change this whenever the notice changes: citizens are asked to accept again
PRIVACY_CONSENT_REQUIRED = os.environ.get("PRIVACY_CONSENT_REQUIRED", "0") == "1"  # prod.py: on in production
# reporter's name and phone are kept 2 years after a complaint is closed, then removed
PRIVACY_RETENTION_DAYS = int(os.environ.get("PRIVACY_RETENTION_DAYS", "730"))
MESSAGE_RETENTION_DAYS = int(os.environ.get("MESSAGE_RETENTION_DAYS", "180"))  # SMS/email log
NOTIFICATION_RETENTION_DAYS = int(os.environ.get("NOTIFICATION_RETENTION_DAYS", "365"))  # read notifications
GRIEVANCE_OFFICER_NAME = os.environ.get("GRIEVANCE_OFFICER_NAME", "To be appointed by GVMC")
GRIEVANCE_OFFICER_DESIGNATION = os.environ.get("GRIEVANCE_OFFICER_DESIGNATION", "Grievance Officer (personal data)")
GRIEVANCE_OFFICER_EMAIL = os.environ.get("GRIEVANCE_OFFICER_EMAIL", "privacy@civicpulse.local")
GRIEVANCE_OFFICER_PHONE = os.environ.get("GRIEVANCE_OFFICER_PHONE", "")
GRIEVANCE_OFFICER_ADDRESS = os.environ.get("GRIEVANCE_OFFICER_ADDRESS",
                                           "Greater Visakhapatnam Municipal Corporation, Tenneti Bhavan, Visakhapatnam")

# ---------------------------------------------------------------- cache and background jobs (production phase P6)
# With REDIS_URL: one cache shared by every Gunicorn process and worker (rate limits, cached dashboards, job locks),
# and Celery runs the background jobs. Without it (tests, a quick laptop run): memory cache and the old worker.
REDIS_URL = os.environ.get("REDIS_URL", "")
JOB_RUNNER = "celery" if REDIS_URL else "apscheduler"
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL,
                          "KEY_PREFIX": "civicpulse", "TIMEOUT": 300}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_TASK_ALWAYS_EAGER = not REDIS_URL  # no queue: run a queued task straight away
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_ACKS_LATE = True  # a task interrupted by a worker restart is run again
CELERY_WORKER_HIJACK_ROOT_LOGGER = False  # phase P8: workers write the same JSON lines as the API
CELERY_WORKER_PREFETCH_MULTIPLIER = 1  # long jobs (forecasts) do not hold up short ones (SMS)
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TIMEZONE = TIME_ZONE
try:
    from celery.schedules import crontab

    CELERY_BEAT_SCHEDULE = {
        "overdue": {"task": "civicpulse.overdue", "schedule": crontab(minute="*/15")},
        "escalation": {"task": "civicpulse.escalation", "schedule": crontab(minute="2-59/15")},
        "priority": {"task": "civicpulse.priority", "schedule": crontab(minute=5)},
        "outbox": {"task": "civicpulse.outbox", "schedule": 60.0},
        "hotspots": {"task": "civicpulse.hotspots", "schedule": crontab(hour=2, minute=0)},
        "forecasts": {"task": "civicpulse.forecasts", "schedule": crontab(hour=3, minute=0, day_of_week="mon")},
        "ml": {"task": "civicpulse.ml", "schedule": crontab(hour=3, minute=30, day_of_week="mon")},
        "digest": {"task": "civicpulse.digest", "schedule": crontab(hour=8, minute=0)},
        "monthly_report": {"task": "civicpulse.monthly_report", "schedule": crontab(hour=6, minute=0, day_of_month=1)},
        "audit_check": {"task": "civicpulse.audit_check", "schedule": crontab(hour=1, minute=30)},
        "retention": {"task": "civicpulse.retention", "schedule": crontab(hour=3, minute=45)},
        "accounts": {"task": "civicpulse.accounts", "schedule": crontab(hour=4, minute=15)},  # auth plan A6
        "access_review": {"task": "civicpulse.access_review", "schedule": crontab(hour=6, minute=30, day_of_month=1)},
    }
except ImportError:  # image built before phase P6
    CELERY_BEAT_SCHEDULE = {}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")

# ---- browser sessions (auth plan A2, apps/accounts/sessions.py)
# Secure cookies (and the __Host- names) need HTTPS; plain-HTTP test servers and localhost use the plain names.
AUTH_COOKIE_SECURE = os.environ.get("HTTPS", "0") == "1"
# Also hand out JWT tokens at sign-in (only for machine clients; never needed by the website)
AUTH_ISSUE_JWT = os.environ.get("AUTH_ISSUE_JWT", "0") == "1"
# Accept Bearer tokens. Leave on for a week after A2 is deployed (tokens browsers already hold), then set 0
# unless a machine client uses the API.
AUTH_ACCEPT_BEARER = os.environ.get("AUTH_ACCEPT_BEARER", "1") == "1"
# Minutes of inactivity, and minutes in total, before a session ends (per role)
SESSION_POLICY = {
    "admin": (15, 8 * 60),
    "commissioner": (30, 12 * 60),
    "officer": (30, 12 * 60),
    "reviewer": (30, 12 * 60),
    "field": (120, 14 * 60),         # a shift; phones in the field
    "citizen": (30 * 24 * 60, 180 * 24 * 60),  # their own phone
    "default": (30, 12 * 60),
}
# ---- abuse limits (auth plan A3, apps/accounts/abuse.py)
# Sign-in texts per number per day; the proof-of-work check from this many texts per IP per hour; texts per day for
# the whole site (paid messages: SMS pumping protection). Codes work only in the browser that asked (OTP_BIND_DEVICE).
OTP_PER_NUMBER_DAY = int(os.environ.get("OTP_PER_NUMBER_DAY", "10"))
OTP_CHALLENGE_AFTER = int(os.environ.get("OTP_CHALLENGE_AFTER", "2"))
SMS_DAILY_LIMIT = int(os.environ.get("SMS_DAILY_LIMIT", "2000"))
OTP_BIND_DEVICE = os.environ.get("OTP_BIND_DEVICE", "1") == "1"
# Work for the proof-of-work check (average 25,000 hashes: about a second on a phone)
ALTCHA_MAXNUMBER = int(os.environ.get("ALTCHA_MAXNUMBER", "50000"))
CSRF_COOKIE_SECURE = AUTH_COOKIE_SECURE
CSRF_COOKIE_NAME = "__Host-csrftoken" if AUTH_COOKIE_SECURE else "csrftoken"
CSRF_COOKIE_SAMESITE = "Lax"
# the development website (npm run dev) runs on another port: it may send cookies and must pass the CSRF check
CORS_ALLOW_CREDENTIALS = True
CORS_EXPOSE_HEADERS = ["X-Session-Expires", "X-Request-ID"]
CSRF_TRUSTED_ORIGINS = list(CORS_ALLOWED_ORIGINS)


# ---- operations (production phase P8)
# Logs: 'plain' for a terminal, 'json' (production default) for Loki. See apps/core/logjson.py.
from apps.core.logjson import logging_config  # noqa: E402

LOG_FORMAT = os.environ.get("LOG_FORMAT", "plain")
LOGGING = logging_config(LOG_FORMAT, os.environ.get("LOG_LEVEL", "INFO"))
# Shown in civicpulse_build_info and error reports; set by the release (P9), e.g. 1.4.0 or a git hash
APP_VERSION = os.environ.get("APP_VERSION", "dev")
# Prometheus reads /api/metrics/ with "Authorization: Bearer <METRICS_TOKEN>". Empty = only with DEBUG on.
METRICS_TOKEN = os.environ.get("METRICS_TOKEN", "")
