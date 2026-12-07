import io
from datetime import timedelta

import pytest
from apps.core.models import Category, Department, SystemConfig
from apps.geo.models import Ward, WeatherDay
from django.core.cache import cache
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.complaints.models import Complaint, StatusEvent
from apps.core import clock

PASSWORD = "test-pass-123"


@pytest.fixture(autouse=True)
def _gov_sign_in_off(settings):
    """Captcha, the citizen registration form and staff SMS / email codes are tested in test_auth_gov.py; elsewhere they
    would only add steps to every sign-in."""
    settings.CAPTCHA_REQUIRED = False
    settings.CITIZEN_PROFILE_REQUIRED = False
    settings.STAFF_SMS_OTP = False
    settings.STAFF_EMAIL_OTP = False


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    cache.clear()  # login throttle counters must not leak between tests
    clock.reset_cache()  # the demo clock re-reads the seed time (seeded tests start it at the reference date)


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def make_user(db):
    def make(role="citizen", email=None, **extra):
        email = email or f"{role}.{User.objects.count()}@test.in"
        extra.setdefault("full_name", f"Test {role.title()}")
        extra.setdefault("staff_code", "T")
        return User.objects.create_user(email=email, password=PASSWORD, role=role, **extra)
    return make


@pytest.fixture
def login():
    """login(user) → APIClient signed in with the session cookie, like the website (auth plan A2)."""
    def do(user):
        client = APIClient()
        res = client.post("/api/auth/login/", {"email": user.email, "password": PASSWORD}, format="json")
        assert res.status_code == 200, res.content
        return client
    return do


class TokenClient(APIClient):
    """A machine client: keeps no cookies and is signed in only by the Bearer token it is given."""

    def request(self, **kwargs):
        response = super().request(**kwargs)
        self.cookies.clear()
        return response


@pytest.fixture
def token_api(settings):
    """For tests of the JWT path (machine clients): sign-in answers include tokens; no cookies are kept."""
    settings.AUTH_ISSUE_JWT = True
    settings.OTP_BIND_DEVICE = False  # a machine client keeps no cookie, so SMS codes cannot be tied to it
    return TokenClient()


@pytest.fixture
def reference(db):
    """A small slice of reference data (2 departments, 3 categories, 2 wards, 3 weather days)."""
    roads = Department.objects.create(code="roads", name="Roads & Buildings", head_name="G. Ramesh Babu")
    drainage = Department.objects.create(code="drainage", name="Drainage", head_name="K. Srinivas")
    Category.objects.create(code="pothole", name="Pothole", department=roads, severity=0.6, sla_hours=72,
                            color="#9C755F")
    Category.objects.create(code="open_manhole", name="Open Manhole", department=drainage, severity=1, sla_hours=6,
                            is_safety=True, color="#E15759")
    Category.objects.create(code="old_type", name="Retired", department=roads, severity=0.1, sla_hours=10,
                            is_active=False)
    ring = [[83.2, 17.7], [83.3, 17.7], [83.3, 17.8], [83.2, 17.8], [83.2, 17.7]]
    square = {"type": "Polygon", "coordinates": [ring]}
    Ward.objects.create(number=1, name="Madhurawada", zone="Zone 1", population=59791, area_km2=6.22, density=9613,
                        boundary=square)
    ring2 = [[83.3, 17.7], [83.4, 17.7], [83.4, 17.8], [83.3, 17.8], [83.3, 17.7]]  # east of ward 1
    Ward.objects.create(number=2, name="Kommadi", zone="Zone 1", population=41000, area_km2=5.0, density=8200,
                        boundary={"type": "Polygon", "coordinates": [ring2]})
    for day, rain in [("2026-10-01", 0), ("2026-10-02", 12.5), ("2026-10-03", 40)]:
        WeatherDay.objects.create(date=day, rainfall_mm=rain, temp_max_c=31, humidity=80, source="test")
    SystemConfig.objects.create(key="default", data={"weights": {"severity": 0.3, "overdue": 0.25}})
    return {"roads": roads, "drainage": drainage}


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path  # uploaded photos go to a temporary folder, never the live MinIO bucket
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    }


@pytest.fixture(autouse=True)
def _eager_celery(settings):
    """Run Celery tasks in-process during tests even when REDIS_URL is set in Docker Compose."""
    from civicpulse import celery_app

    settings.CELERY_TASK_ALWAYS_EAGER = True
    if celery_app is None:
        yield
        return
    prev = celery_app.conf.task_always_eager
    celery_app.conf.task_always_eager = True
    try:
        yield
    finally:
        celery_app.conf.task_always_eager = prev


@pytest.fixture
def world(reference, make_user):
    """Reference data, one user per role, and three complaints."""
    people = {
        "citizen": make_user("citizen", full_name="Lakshmi Prasanna", phone="+91 98480 12345"),
        "other_citizen": make_user("citizen", full_name="Ravi Kumar"),
        "officer": make_user("officer", full_name="K. Ravi Teja"),
        "field": make_user("field", full_name="B. Suresh Kumar", department=reference["drainage"]),
        "roads_field": make_user("field", full_name="D. Rajesh", department=reference["roads"]),
        "reviewer": make_user("reviewer", full_name="M. Anitha Devi", department=reference["drainage"]),
        "commissioner": make_user("commissioner"),
        "admin": make_user("admin"),
    }
    people["officer"].wards.set(Ward.objects.all())
    now = timezone.now()
    manhole, pothole = Category.objects.get(code="open_manhole"), Category.objects.get(code="pothole")

    def complaint(code, cat, ward, citizen, **extra):
        c = Complaint.objects.create(
            code=code, category=cat, department=cat.department, description="Test complaint description",
            lat=extra.pop("lat", 17.75), lng=extra.pop("lng", 83.25), ward_id=ward, citizen=citizen,
            citizen_name=citizen.full_name,
            citizen_phone="+91 98480 12345", created_at=now - timedelta(days=2),
            due_at=now - timedelta(days=2) + timedelta(hours=cat.sla_hours), **extra,
        )
        StatusEvent.objects.create(complaint=c, status="Submitted", at=c.created_at, by_name=citizen.full_name)
        return c

    complaint("CP-AP-00001", manhole, 1, people["citizen"], is_safety=True, priority="High")
    complaint("CP-AP-00002", pothole, 2, people["other_citizen"], lng=83.35)
    complaint("CP-AP-00003", pothole, 1, people["citizen"], status="Closed", lat=17.71, lng=83.21)
    return people


def png_bytes(size=(2400, 1200)):
    buf = io.BytesIO()
    Image.new("RGB", size, (120, 140, 160)).save(buf, "PNG")
    buf.seek(0)
    buf.name = "photo.png"
    return buf
