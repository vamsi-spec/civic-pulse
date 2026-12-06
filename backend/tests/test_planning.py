import pytest

pytestmark = pytest.mark.django_db


def test_simulation_endpoint(world, login):
    api = login(world["commissioner"])
    res = api.post("/api/simulation/run/", {"crews": 2, "hoursPerDay": 6, "days": 5, "seeds": 1}, format="json")
    assert res.status_code == 200, res.content
    body = res.json()
    assert [r["id"] for r in body["rows"]] == ["oldest", "severity", "safety", "civicpulse", "greedy", "ilp"]
    assert body["backlog"] == 2 and len(body["rows"][0]["backlogSeries"]) == 6
    assert api.post("/api/simulation/run/", {"days": 500}, format="json").status_code == 400
    assert login(world["citizen"]).post("/api/simulation/run/", {}, format="json").status_code == 403


def test_relationships_and_equity_endpoints(world, login):
    api = login(world["officer"])
    rel = api.get("/api/analytics/relationships/").json()
    assert set(rel) >= {"nodes", "rules", "transactions", "windowDays"}
    assert {n["id"] for n in rel["nodes"]} >= {"pothole", "open_manhole"} and "name" in rel["nodes"][0]
    eq = api.get("/api/analytics/equity/").json()
    assert set(eq["summary"]) == {"giniPer1000", "giniResolution", "avgPer1000", "blindSpots"}
    assert [w["ward"] for w in eq["wards"]] == [1, 2]
