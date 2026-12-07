"""
PostGIS spatial queries and private photo storage (production phase P6).
Spatial tests need the postgis/postgis database image (docker-compose.yml); they are skipped on plain PostgreSQL.
"""

from urllib.parse import parse_qs, urlparse

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from apps.complaints.models import Complaint
from apps.geo import spatial


@pytest.fixture(autouse=True)
def _fresh_check():
    spatial._checked.clear()  # the test database is checked on its own


@pytest.fixture
def postgis(db):
    if not spatial.has_postgis():
        pytest.skip("database has no PostGIS")


@pytest.mark.django_db
def test_postgis_is_installed_in_the_docker_database():
    assert spatial.has_postgis(), "docker-compose.yml should use the postgis/postgis image (phase P6)"


def test_ward_lookup_in_the_database(postgis, reference):
    assert spatial.ward_at(17.75, 83.25) == 1
    assert spatial.ward_at(17.75, 83.35) == 2
    assert spatial.ward_at(17.7500, 83.1997) == 1  # 30 m outside the edge: nearest ward (simplified borders)
    assert spatial.ward_at(17.75, 83.10) is None  # far outside GVMC


def test_geometry_follows_the_complaint(postgis, world):
    c = Complaint.objects.get(code="CP-AP-00002")
    Complaint.objects.filter(pk=c.pk).update(lat=17.76, lng=83.36)
    with connection.cursor() as cur:
        cur.execute("SELECT ST_Y(geom), ST_X(geom) FROM complaints_complaint WHERE id = %s", [c.pk])
        assert cur.fetchone() == pytest.approx((17.76, 83.36))


def test_nearby_search_uses_real_distances(postgis, world):
    near = set(Complaint.objects.filter(spatial.within(500, 17.7505, 83.2505)).values_list("code", flat=True))
    assert near == {"CP-AP-00001"}  # about 75 m away; the others are kilometres away
    assert Complaint.objects.filter(spatial.within(50, 17.7505, 83.2505)).count() == 0


def test_new_complaint_gets_its_ward_from_postgis(postgis, world, login):
    res = login(world["citizen"]).post("/api/complaints/", {"category": "pothole", "lat": 17.76, "lng": 83.36,
                                                            "description": "Pothole in front of the school"},
                                       format="json")
    assert res.status_code == 201 and res.json()["ward"] == 2
    outside = login(world["citizen"]).post("/api/complaints/", {"category": "pothole", "lat": 17.0, "lng": 82.0,
                                                                "description": "Pothole far outside the city"},
                                           format="json")
    assert outside.status_code == 400


def test_photo_links_are_signed_for_the_public_address(settings):
    from apps.core.storage import PrivateMediaStorage

    settings.S3_PUBLIC_ENDPOINT = "http://localhost:9000"
    settings.AWS_ACCESS_KEY_ID, settings.AWS_SECRET_ACCESS_KEY = "civicpulse", "secret"
    settings.AWS_S3_REGION_NAME, settings.AWS_QUERYSTRING_EXPIRE = "ap-south-1", 3600
    PrivateMediaStorage._public = None
    url = PrivateMediaStorage(bucket_name="civicpulse-media").url("complaints/2026/12/photo.jpg")
    parsed = urlparse(url)
    q = parse_qs(parsed.query)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == \
        "http://localhost:9000/civicpulse-media/complaints/2026/12/photo.jpg"
    assert q["X-Amz-Expires"] == ["3600"] and "X-Amz-Signature" in q
    PrivateMediaStorage._public = None


def test_copy_command_needs_object_storage(settings):
    settings.S3_BUCKET = ""
    with pytest.raises(CommandError):
        call_command("move_media_to_storage")


def test_reassign_wards_after_new_boundaries(postgis, world, capsys):
    """docs/runbooks/add-ward-or-department.md: complaints follow their location into the new ward."""
    from apps.core.models import AuditLog

    Complaint.objects.filter(code="CP-AP-00001").update(ward_id=2)  # as if ward 2's old border covered this point
    call_command("reassign_wards")
    assert "1 would change ward" in capsys.readouterr().out
    assert Complaint.objects.get(code="CP-AP-00001").ward_id == 2  # report only
    call_command("reassign_wards", "--commit")
    assert Complaint.objects.get(code="CP-AP-00001").ward_id == 1
    assert Complaint.objects.get(code="CP-AP-00002").ward_id == 2  # already right: untouched
    assert AuditLog.objects.filter(action="Wards reassigned").count() == 1
