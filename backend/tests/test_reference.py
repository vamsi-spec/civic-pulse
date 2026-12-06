"""Reference endpoints must return the same field names as the demo JSON files."""

import json

import pytest
from django.conf import settings

from apps.core.models import AuditLog

pytestmark = pytest.mark.django_db
DEMO = settings.DEMO_DATA_DIR


def demo_keys(name, pick=lambda d: d[0]):
    path = DEMO / name
    if not path.exists():
        pytest.skip("demo data folder not mounted")
    with open(path, encoding="utf-8") as f:
        return set(pick(json.load(f)))


def test_categories_shape(api, reference):
    res = api.get("/api/categories/")
    assert res.status_code == 200
    data = res.json()
    assert [c["id"] for c in data] == ["open_manhole", "pothole"]  # inactive one hidden
    assert set(data[0]) == demo_keys("categories.json")
    assert data[0]["safety"] is True and data[0]["slaHours"] == 6 and data[0]["dept"] == "drainage"


def test_departments_shape(api, reference):
    data = api.get("/api/departments/").json()
    assert len(data) == 2
    assert set(data[0]) == demo_keys("departments.json")


def test_wards_geojson_shape(api, reference):
    geo = api.get("/api/wards/geojson/").json()
    assert geo["type"] == "FeatureCollection" and len(geo["features"]) == 2
    assert geo["features"][0]["geometry"]["type"] == "Polygon"
    assert set(geo["features"][0]["properties"]) == demo_keys("wards.geojson", lambda d: d["features"][0]["properties"])
    wards = api.get("/api/wards/").json()
    assert wards[0]["name"] == "Madhurawada" and wards[0]["population"] == 59791


def test_weather_shape_and_range(api, reference):
    data = api.get("/api/weather/").json()
    assert len(data) == 3
    assert set(data[0]) == demo_keys("weather.json")
    assert len(api.get("/api/weather/?from=2026-10-02").json()) == 2


def test_meta_counts(api, reference):
    data = api.get("/api/meta/").json()
    assert data["counts"]["wards"] == 2
    assert data["counts"]["complaints"] == 0


def test_config_read_needs_login_and_only_admin_writes(api, make_user, login, reference):
    assert api.get("/api/config/").status_code == 401

    client = login(make_user("officer"))
    assert client.get("/api/config/").json()["weights"]["severity"] == 0.3
    assert client.put("/api/config/", {"weights": {"severity": 0.5}}, format="json").status_code == 403

    client = login(make_user("admin"))
    new = {"weights": {"severity": 0.4, "overdue": 0.25}}
    res = client.put("/api/config/", new, format="json")
    assert res.status_code == 200 and res.json()["weights"]["severity"] == 0.4
    entry = AuditLog.objects.get(action="Configuration changed")
    assert entry.role == "admin" and "weights" in entry.details
