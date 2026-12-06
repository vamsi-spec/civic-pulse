"""
Production (docker-compose.prod.yml): Gunicorn behind Nginx, debug off.
Nginx serves the React build, /static/ and /media/; Django only answers /api/ and /admin/.
"""

import os
from datetime import timedelta

from .base import *  # noqa: F401,F403
from .base import env_list

DEBUG = False
# A production server runs as production unless this is the separate demo environment (APP_MODE=demo)
APP_MODE = os.environ.get("APP_MODE", "production").strip().lower()
if APP_MODE not in ("demo", "production"):
    raise RuntimeError("APP_MODE must be 'demo' or 'production'")
DEMO_CLOCK = APP_MODE == "demo" and os.environ.get("DEMO_CLOCK", "1") == "1"
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]  # must be set; no default in production
if len(SECRET_KEY) < 40 or SECRET_KEY.startswith("change-me"):
    raise RuntimeError("Set DJANGO_SECRET_KEY to a long random value (see deploy/README.md).")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS:
    raise RuntimeError("Set DJANGO_ALLOWED_HOSTS, for example civicpulse.example.org,203.0.113.10")
CSRF_HOSTS = list(ALLOWED_HOSTS)
ALLOWED_HOSTS += ["localhost", "127.0.0.1", "backend"]  # container health check and the load_test command

# The site and the API share one address, so the browser needs no CORS. Admin forms need the origin listed.
HTTPS = os.environ.get("HTTPS", "0") == "1"
CSRF_TRUSTED_ORIGINS = [f"{'https' if HTTPS else 'http'}://{h}" for h in CSRF_HOSTS]

# Account security defaults follow APP_MODE (base.py computed them before APP_MODE was known here)
_production = APP_MODE == "production"
if "MFA_REQUIRED_ROLES" not in os.environ:  # auth plan A4: every staff role (grace periods in MFA_GRACE_DAYS)
    MFA_REQUIRED_ROLES = ("admin", "commissioner", "officer", "reviewer", "field") if _production else ()
if "ADMIN_FOUR_EYES" not in os.environ:
    ADMIN_FOUR_EYES = _production
if "OFFICER_WARD_SCOPING" not in os.environ:
    OFFICER_WARD_SCOPING = _production
if "PRIVACY_CONSENT_REQUIRED" not in os.environ:  # phase P7: citizens accept the privacy notice first
    PRIVACY_CONSENT_REQUIRED = _production
if "ACCESS_TOKEN_MINUTES" not in os.environ:
    SIMPLE_JWT = {**SIMPLE_JWT, "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15 if _production else 60)}  # noqa: F405
if "FRONTEND_URL" not in os.environ:  # setup and reset links point at this site
    FRONTEND_URL = f"{'https' if HTTPS else 'http'}://{CSRF_HOSTS[0]}"
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")

# Nginx terminates HTTPS and tells Django through this header.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
# auth plan A2: the website's session cookie (and the CSRF cookie) are Secure and use __Host- names over HTTPS
AUTH_COOKIE_SECURE = HTTPS
CSRF_COOKIE_NAME = "__Host-csrftoken" if HTTPS else "csrftoken"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if HTTPS:
    SECURE_HSTS_SECONDS = int(os.environ.get("HSTS_SECONDS", "3600"))  # raise to 31536000 once all is well

DATABASES = {**DATABASES, "default": {**DATABASES["default"], "CONN_MAX_AGE": 300}}  # noqa: F405 (copy, not change)
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024  # photos; Nginx allows the same

# Phase P8: JSON log lines for Loki (one per request, plus jobs and errors); error reports when SENTRY_DSN is set
from apps.core import errors as _errors  # noqa: E402
from apps.core.logjson import logging_config  # noqa: E402

LOGGING = logging_config(os.environ.get("LOG_FORMAT", "json"), os.environ.get("LOG_LEVEL", "INFO"))
ERROR_TRACKING = _errors.init(APP_MODE, APP_VERSION)  # noqa: F405
