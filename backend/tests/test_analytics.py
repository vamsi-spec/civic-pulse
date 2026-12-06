import pytest

pytestmark = pytest.mark.django_db


def test_kpis(world, login):
    k = login(world["officer"]).get("/api/analytics/kpis/").json()
    assert k["total"] == 3 and k["open"] == 2 and k["resolved"] == 1
    assert k["safetyOpen"] == 1
    assert set(k) == {"total", "open", "resolved", "overdueOpen", "overduePct", "safetyOpen", "relatedGroups",
                      "highRiskWards", "medianResolutionHours"}


def test_breakdowns(world, login):
    api = login(world["officer"])
    cats = api.get("/api/analytics/by-category/").json()
    assert cats[0]["id"] == "pothole" and cats[0]["count"] == 2  # sorted by count
    wards = api.get("/api/analytics/by-ward/?ward=1").json()  # ward filter is ignored here
    assert [w["ward"] for w in wards] == [1, 2] and wards[0]["count"] == 2
    depts = api.get("/api/analytics/by-department/").json()
    assert {d["id"]: d["count"] for d in depts} == {"roads": 2, "drainage": 1}
    trend = api.get("/api/analytics/trend/").json()
    assert sum(t["received"] for t in trend) == 3 and len(trend[0]["month"]) == 7
    assert api.get("/api/analytics/kpis/?ward=2").json()["total"] == 1


def test_actions_and_permissions(world, login):
    assert login(world["officer"]).get("/api/analytics/actions/").status_code == 200
    assert login(world["citizen"]).get("/api/analytics/kpis/").status_code == 403
