import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from analytics_engine import equity, relationships, simulator

FIXTURE = Path(__file__).parent / "fixtures" / "simulator_parity.json"


def test_simulator_matches_the_browser_version():
    """Same inputs as src/utils/simulator.js was run with (fixture made with Node) → same numbers."""
    fx = json.loads(FIXTURE.read_text())
    i = fx["input"]
    rows = simulator.run_simulation(i["backlog"], i["history"], i["categories"], i["referenceDate"], i["params"],
                                    solver="dp")
    assert [r["id"] for r in rows] == [r["id"] for r in fx["expected"]]
    for got, want in zip(rows, fx["expected"], strict=True):
        for key, value in want.items():
            assert got[key] == pytest.approx(value, abs=1e-9), (want["id"], key)


def test_mulberry32_sequence():
    r = simulator.mulberry32(1000)
    assert [round(r(), 6) for _ in range(3)] == [round(x, 6) for x in _js_mulberry(1000, 3)]


def _js_mulberry(seed, n):  # straight transcription of the JavaScript, for comparison
    out = []
    for _ in range(n):
        seed = (seed + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((seed ^ (seed >> 15)) * (1 | seed)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        out.append(((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296)
    return out


@pytest.mark.skipif(not simulator.ilp_available(), reason="PuLP/CBC not installed")
def test_ilp_finds_the_same_optimum_as_dynamic_programming():
    rng = random.Random(5)
    for _ in range(20):
        items = [{"id": k, "hours": rng.choice([1, 1.5, 2, 2.5, 3, 4, 5, 6]), "v": rng.uniform(10, 90)}
                 for k in range(rng.randint(5, 40))]
        cap = rng.choice([7, 14, 21])
        best_dp = sum(i["v"] for i in simulator.knapsack_dp(items, cap))
        best_ilp = sum(i["v"] for i in simulator.knapsack_ilp(items, cap))
        assert best_ilp == pytest.approx(best_dp, rel=1e-6)


def test_policies_respect_daily_capacity():
    jobs = [{"id": k, "created": -k, "due": 10, "sla": 24, "hours": 3, "severity": 0.5, "safety": 0,
             "population": 0.5, "recurrence": 0, "reports": 0} for k in range(20)]
    for p in simulator.POLICIES:
        picked = simulator.pick_jobs(p["id"], jobs, 8, capacity=14, solver="dp")
        assert 3 * len(picked) <= 14 and len(picked) == 4


# ------------------------------------------------------------------ relationships
def test_rules_find_a_planted_pair_and_its_delay():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rng = random.Random(2)
    items = []
    for ward in range(1, 21):
        for week in range(0, 40, 4):
            if rng.random() < 0.6:  # blocked drain, then waterlogging one week later
                items.append({"ward": ward, "category": "drain_blockage",
                              "created_at": start + timedelta(weeks=week, days=1)})
                items.append({"ward": ward, "category": "waterlogging",
                              "created_at": start + timedelta(weeks=week + 1, days=2)})
            if rng.random() < 0.5:
                items.append({"ward": ward, "category": "garbage",
                              "created_at": start + timedelta(weeks=week + rng.randint(0, 3))})
    out = relationships.rules(items, ["drain_blockage", "waterlogging", "garbage"], start=start)
    top = out["rules"][0]
    assert {top["from"], top["to"]} == {"drain_blockage", "waterlogging"} and top["lift"] > 1.3
    forward = next(r for r in out["rules"] if r["from"] == "drain_blockage" and r["to"] == "waterlogging")
    assert forward["lagWeeks"] == 1


# ------------------------------------------------------------------ fairness
def test_gini():
    assert equity.gini([5, 5, 5, 5]) == 0
    assert equity.gini([0, 0, 0, 10]) == pytest.approx(0.75)


def test_blind_spot_flag():
    wards = [{"number": n, "name": f"W{n}", "population": 10_000, "density": d, "drainage_pct": 80,
              "road_density": 10} for n, d in ((1, 5000), (2, 5000), (3, 20000))]
    complaints = [{"ward": 1, "resolution_hours": 10, "is_overdue": False}] * 30 + \
                 [{"ward": 2, "resolution_hours": 20, "is_overdue": True}] * 30 + \
                 [{"ward": 3, "resolution_hours": 30, "is_overdue": False}] * 5
    out = equity.ward_table(wards, complaints, {})
    flags = {w["ward"]: w["blindSpot"] for w in out["wards"]}
    assert flags == {1: False, 2: False, 3: True}  # dense ward that reports little
    assert out["wards"][1]["overduePct"] == 100 and out["summary"]["blindSpots"] == 1
