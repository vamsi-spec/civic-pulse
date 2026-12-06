"""Forecasting engine on a small synthetic city: 4 wards × 2 categories × 40 weeks."""

import random
from datetime import UTC, date, datetime, timedelta

from analytics_engine import forecasting as F

END = datetime(2026, 11, 7, tzinfo=UTC)
CATS = ["drain_blockage", "garbage"]


def synthetic():
    rng = random.Random(3)
    complaints = []
    for week in range(40):
        for ward in (1, 2, 3, 4):
            for cat in CATS:
                rate = ward * (2.0 if cat == "drain_blockage" and week % 13 > 8 else 0.6)  # wet spells
                for _ in range(sum(rng.random() < rate / 5 for _ in range(5))):
                    t = END - timedelta(weeks=40 - week) + timedelta(days=rng.random() * 7)
                    complaints.append({"created_at": t, "ward": ward, "category": cat})
    rain = {date(2025, 1, 1) + timedelta(days=d): (30 if d % 91 > 60 else 0) for d in range(800)}
    wards = {1: 5000, 2: 8000, 3: 11000, 4: 14000}
    return F.add_features(F.weekly_panel(complaints, wards, CATS, rain, END, weeks=40))


def test_features_use_only_the_past():
    df = synthetic()
    row = df[(df["ward"] == 2) & (df["category"] == "garbage") & (df["week"] == 10)].iloc[0]
    series = df[(df["ward"] == 2) & (df["category"] == "garbage")].sort_values("week")["count"].tolist()
    assert row["lag_1"] == series[9] and row["lag_4"] == series[6]
    assert abs(row["mean_4"] - sum(series[6:10]) / 4) < 1e-9
    assert row["y_7"] == series[11]


def test_evaluation_is_chronological_and_picks_lowest_mae():
    rows, split, best, _ = F.evaluate(synthetic(), CATS, test_weeks=8, horizon=7)
    assert {r["model"] for r in rows} >= {"Naive (last week)", "Rolling mean (4 wk)", "Random Forest"}
    assert best["mae"] == min(r["mae"] for r in rows) and sum(1 for r in rows if r.get("selected")) == 1
    assert split["trainTo"] < split["testFrom"] and split["testWeeks"] == 8


def test_payload_has_the_demo_shape():
    names = {1: "A", 2: "B", 3: "C", 4: "D"}
    payload, _ = F.forecast_payload(synthetic(), CATS, names, END.isoformat(), test_weeks=8)
    assert set(payload) >= {"generatedAt", "horizons", "wards", "models", "split", "modelByHorizon", "evaluation"}
    w = payload["wards"][3]
    assert w["wardName"] == "D" and w["risk7"] in ("High", "Medium", "Low")
    c = w["categories"]["drain_blockage"]
    assert len(c["history"]) == 26 and c["pred30"] >= c["pred7"] >= 0
    assert payload["wards"][3]["total7"] > payload["wards"][0]["total7"]  # busier ward forecast higher
