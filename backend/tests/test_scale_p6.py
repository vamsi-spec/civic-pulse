"""
Scale (production phase P6): map clusters, CSV export, and cached dashboard numbers that never go stale.
"""

import csv
import io

from django.core.cache import cache

from apps.complaints import views as complaint_views
from apps.complaints.models import Complaint
from apps.core import datacache


def test_few_complaints_come_back_as_points(world, login):
    body = login(world["officer"]).get("/api/complaints/clusters/?zoom=12").json()
    assert body["mode"] == "points" and body["count"] == 3
    assert {row[0] for row in body["items"]} == {"CP-AP-00001", "CP-AP-00002", "CP-AP-00003"}


def test_many_complaints_are_counted_per_area(world, login, monkeypatch):
    monkeypatch.setattr(complaint_views, "POINTS_LIMIT", 1)
    body = login(world["officer"]).get("/api/complaints/clusters/?zoom=10").json()
    assert body["mode"] == "clusters" and body["fields"] == ["lat", "lng", "count", "safety", "high"]
    assert sum(row[2] for row in body["items"]) == body["count"] == 3
    assert sum(row[3] for row in body["items"]) == 1  # one safety complaint


def test_clusters_follow_the_view_and_the_filters(world, login):
    client = login(world["officer"])
    west = client.get("/api/complaints/clusters/?zoom=14&bbox=17.70,83.20,17.80,83.30").json()
    assert west["count"] == 2  # CP-AP-00002 is at 83.35, east of the box
    assert client.get("/api/complaints/clusters/?zoom=14&status=open").json()["count"] == 2
    assert client.get("/api/complaints/clusters/?zoom=x").status_code == 400
    Complaint.objects.filter(code="CP-AP-00002").update(status="Merged")
    assert client.get("/api/complaints/clusters/").json()["count"] == 2  # merged reports are not drawn twice


def test_csv_export(world, login):
    res = login(world["officer"]).get("/api/complaints/export/?status=open")
    assert res.status_code == 200 and res["Content-Type"].startswith("text/csv")
    text = b"".join(res.streaming_content).decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][:3] == ["ID", "Category", "Description"] and len(rows) == 3  # header + 2 open complaints
    assert login(world["citizen"]).get("/api/complaints/export/").status_code == 403


def test_dashboard_numbers_are_cached_until_a_complaint_changes(world, login):
    client = login(world["officer"])
    first = client.get("/api/analytics/kpis/").json()
    # a bulk update skips Django's save signals: the cached answer is still served …
    Complaint.objects.filter(code="CP-AP-00002").update(status="Closed")
    assert client.get("/api/analytics/kpis/").json() == first
    # … until something marks the data as changed (every normal save does this by itself)
    datacache.bump()
    assert client.get("/api/analytics/kpis/").json()["open"] == first["open"] - 1


def test_a_normal_save_refreshes_the_numbers(world, login):
    client = login(world["officer"])
    before = client.get("/api/analytics/kpis/").json()["total"]
    c = Complaint.objects.get(code="CP-AP-00001")
    c.pk, c.code = None, "CP-AP-00009"
    c.save()
    assert client.get("/api/analytics/kpis/").json()["total"] == before + 1


def test_bulk_changes_bump_once(db):
    cache.delete(datacache.VERSION_KEY)
    start = datacache.data_version()
    with datacache.bulk_changes():
        for _ in range(50):
            datacache.bump()
    assert datacache.data_version() == start + 1
