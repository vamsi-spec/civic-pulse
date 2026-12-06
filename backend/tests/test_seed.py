"""Loads the real demo JSON files (mounted at /demo-data in Docker) and checks the counts."""

import json

import pytest
from apps.geo.models import Ward
from apps.intelligence.models import Alert, DuplicateCandidate, Hotspot, RecurrenceLink
from django.conf import settings
from django.core.management import CommandError, call_command

from apps.accounts.models import User
from apps.complaints.models import Complaint, Evidence, StatusEvent


@pytest.fixture
def api(token_api):
    """These tests check token behaviour (machine clients): no cookie session, tokens in the sign-in answer."""
    return token_api

DATA = settings.DEMO_DATA_DIR
pytestmark = pytest.mark.skipif(not (DATA / "complaints.json").exists(), reason="demo data folder not mounted")


def load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


def linked(name, *keys):
    """Rows whose complaint ids exist (the seed skips the rest). Cluster alerts have no complaint."""
    ids = {c["id"] for c in load("complaints.json")}
    return [r for r in load(name) if all(r.get(k) in ids for k in keys)]


@pytest.fixture
def seeded(db):
    call_command("seed_demo", password="test-pass-123")


def test_counts_match_json(seeded):
    complaints = load("complaints.json")
    assert Complaint.objects.count() == len(complaints)
    assert StatusEvent.objects.count() == sum(len(c["history"]) for c in complaints)
    assert Ward.objects.count() == len(load("wards.geojson")["features"])
    assert DuplicateCandidate.objects.count() == len(linked("duplicates.json", "a", "b"))
    assert RecurrenceLink.objects.count() == len(linked("recurrences.json", "earlierId", "laterId"))
    assert Hotspot.objects.count() == len(load("hotspots.json")["hotspots"])
    assert Evidence.objects.count() == len(linked("evidence.json", "complaintId"))
    assert Complaint.objects.filter(is_overdue=True).count() == sum(1 for c in complaints if c["overdue"])


def test_demo_accounts_can_log_in(seeded):
    officer = User.objects.get(email="demo.officer@civicpulse.in")
    assert officer.check_password("test-pass-123")
    assert officer.role == "officer"
    demo_officer = next(u for u in load("users.json") if u["name"] == "K. Ravi Teja")
    assert sorted(officer.wards.values_list("number", flat=True)) == sorted(demo_officer["wards"])

    citizen = User.objects.get(email="demo.citizen@civicpulse.in")
    assert citizen.complaints.count() == sum(1 for c in load("complaints.json") if c["citizen"] == citizen.full_name)

    field = User.objects.get(email="demo.field@civicpulse.in")
    assert field.department_id == "drainage"


def test_second_load_needs_reset(seeded):
    with pytest.raises(CommandError):
        call_command("seed_demo")
    call_command("seed_demo", reset=True, password="x")
    assert Complaint.objects.count() == len(load("complaints.json"))


def test_api_lists_every_seeded_complaint(seeded, api):
    res = api.post("/api/auth/login/", {"email": "demo.officer@civicpulse.in", "password": "test-pass-123"},
                   format="json")
    api.credentials(HTTP_AUTHORIZATION="Bearer " + res.json()["access"])
    complaints = load("complaints.json")
    data = api.get("/api/complaints/?page_size=10000").json()
    assert data["count"] == len(complaints)
    open_count = api.get("/api/complaints/?status=open&page_size=1").json()["count"]
    assert open_count == sum(1 for c in complaints if c["isOpen"])
    one = api.get(f"/api/complaints/{complaints[0]['id']}/").json()
    assert len(one["history"]) == len(complaints[0]["history"])
    assert set(complaints[0]) - set(one) == set()  # every demo field is present


# ------------------------------------------------------------------ B4: analytics and algorithms on the full data
def test_kpis_match_demo_formula(seeded, api):
    """Same numbers the demo's analyticsService computes in the browser from complaints.json."""
    res = api.post("/api/auth/login/", {"email": "demo.officer@civicpulse.in", "password": "test-pass-123"},
                   format="json")
    api.credentials(HTTP_AUTHORIZATION="Bearer " + res.json()["access"])
    c = load("complaints.json")
    real = [x for x in c if x["status"] != "Merged"]
    k = api.get("/api/analytics/kpis/").json()
    assert k["total"] == len(c)
    assert k["open"] == sum(1 for x in real if x["isOpen"])
    assert k["resolved"] == sum(1 for x in real if x["status"] in ("Resolved", "Closed"))
    assert k["overdueOpen"] == sum(1 for x in real if x["isOpen"] and x["overdue"])
    assert k["relatedGroups"] == len({x["groupId"] for x in c if x["groupId"]})
    wards = api.get("/api/analytics/by-ward/").json()
    assert sum(w["count"] for w in wards) == len(real)


def test_cluster_alerts_are_loaded(seeded):
    assert Alert.objects.count() == len(linked("alerts.json", "complaintId")) + sum(
        1 for a in load("alerts.json") if not a.get("complaintId"))


def test_priority_formula_reproduces_demo_scores(seeded):
    from apps.intelligence import jobs

    jobs.recompute_priorities()
    want = {x["id"]: x["priorityScore"] for x in load("complaints.json")}
    got = dict(Complaint.objects.values_list("code", "priority_score"))
    same = sum(1 for code, score in got.items() if abs(score - want[code]) <= 0.5)
    assert same / len(got) >= 0.95  # open complaints drift slightly as the clock moves on


def test_hotspots_recover_planted(seeded):
    from apps.intelligence import jobs

    run = jobs.run_hotspots()
    found, total = map(int, run.metrics["dbscan"]["plantedRecovered"].split("/"))
    assert total >= 10 and found >= total - 1
    assert run.metrics["dbscan"]["silhouette"] > 0.5


def test_duplicate_detector_quality(seeded):
    from apps.intelligence import jobs

    m = jobs.evaluate_duplicates()
    assert m["precision"] >= 0.8 and m["recall"] >= 0.85


def test_repeat_detector_quality(seeded):
    from apps.intelligence import jobs

    m = jobs.evaluate_recurrence()
    # 98-ward dataset has high background density in small urban wards, so 100m/90d flags more coincidences
    assert m["positives"] >= 40 and m["recall"] >= 0.7 and m["precision"] >= 0.15


def test_forecasting_on_full_data(seeded, api):
    from apps.forecasting.jobs import run_forecasts
    from apps.forecasting.models import ModelVersion

    run = run_forecasts()
    p = run.payload
    assert len(p["wards"]) == len(load("wards.geojson")["features"]) and set(p["modelByHorizon"]) == {"7", "14", "30"}
    for _h, e in p["evaluation"].items():
        assert sum(1 for m in e["models"] if m.get("selected")) == 1
        baseline = min(m["mae"] for m in e["models"] if m["type"] == "Baseline")
        assert min(m["mae"] for m in e["models"]) <= baseline
    assert ModelVersion.objects.filter(is_active=True).count() == 3

    res = api.post("/api/auth/login/", {"email": "demo.officer@civicpulse.in", "password": "test-pass-123"},
                   format="json")
    api.credentials(HTTP_AUTHORIZATION="Bearer " + res.json()["access"])
    data = api.get("/api/forecasts/").json()
    assert data["source"] == "server"
    assert api.get("/api/forecasts/wards/1/").json()["ward"] == 1
    assert api.get("/api/analytics/kpis/").json()["highRiskWards"] == sum(
        1 for w in data["wards"] if w["risk7"] == "High")


def test_ml_models_on_full_data(seeded, api, settings, tmp_path):
    from apps.forecasting import ml

    settings.ML_MODELS_DIR = tmp_path
    clf = ml.train_classifier().metrics
    used = clf["models"][-1]
    assert used["selected"] and used["unseenTemplates"]["accuracy"] >= 0.9 and used["external"]["accuracy"] >= 0.8
    risk = ml.train_sla_risk().metrics
    assert sum(1 for m in risk["models"] if m.get("selected")) == 1 and risk["split"]["test"] > 300

    res = api.post("/api/auth/login/", {"email": "demo.officer@civicpulse.in", "password": "test-pass-123"},
                   format="json")
    api.credentials(HTTP_AUTHORIZATION="Bearer " + res.json()["access"])
    code = load("complaints.json")[-1]["id"]
    r = api.get(f"/api/complaints/{code}/sla-risk/").json()
    assert 0 <= r["probability"] <= 1 and r["level"] in ("High", "Medium", "Low") and r["reasons"]
    assert api.get("/api/ml/evaluation/").json()["sla_risk"]["algorithm"]


def test_relationships_and_fairness_on_full_data(seeded, api):
    res = api.post("/api/auth/login/", {"email": "demo.commissioner@civicpulse.in", "password": "test-pass-123"},
                   format="json")
    api.credentials(HTTP_AUTHORIZATION="Bearer " + res.json()["access"])
    rules = api.get("/api/analytics/relationships/").json()["rules"]
    drain = next(r for r in rules if r["from"] == "drain_blockage" and r["to"] == "waterlogging")
    assert drain["lift"] > 1.5 and drain["lagWeeks"] == 1
    eq = api.get("/api/analytics/equity/").json()
    demo = load("equity.json")["summary"]
    assert eq["summary"]["blindSpots"] == demo["blindSpots"]
    assert eq["summary"]["giniPer1000"] == pytest.approx(demo["giniPer1000"], abs=0.01)
    sim = api.post("/api/simulation/run/", {"days": 7, "seeds": 1}, format="json").json()
    assert sim["backlog"] > 100 and len(sim["rows"]) == 6
