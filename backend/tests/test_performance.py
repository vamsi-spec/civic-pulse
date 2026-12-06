"""B8.2: the map points endpoint and the load-test command (run on a tiny copy of the data)."""

import json

import pytest
from django.core.management import call_command

from apps.complaints.models import Complaint, StatusEvent

pytestmark = pytest.mark.django_db


def test_points_are_compact_and_filterable(world, login):
    api = login(world["officer"])
    data = api.get("/api/complaints/points/").json()
    assert data["count"] == 3 and data["fields"][:3] == ["id", "lat", "lng"]
    assert all(len(r) == len(data["fields"]) for r in data["rows"])
    assert api.get("/api/complaints/points/?ward=2").json()["count"] == 1
    assert "citizen" not in json.dumps(data)


def test_load_test_adds_times_and_removes(world, settings):
    call_command("load_test", complaints=40, repeat=1)
    assert Complaint.objects.count() == 3 and not StatusEvent.objects.filter(note="Load test").exists()
    report = json.loads((settings.MEDIA_ROOT / "perf" / "load_test_43.json").read_text())
    assert report["complaints"] == 43
    timed = [r for r in report["results"] if "medianMs" in r]
    assert any(r["url"] == "/api/complaints/points/" for r in timed)


def test_load_test_keep_then_cleanup(world):
    call_command("load_test", complaints=10, repeat=1, keep=True)
    assert Complaint.objects.filter(code__startswith="LT-").count() == 10
    call_command("load_test", cleanup=True)
    assert not Complaint.objects.filter(code__startswith="LT-").exists()
