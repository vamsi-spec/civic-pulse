from datetime import UTC, datetime, timedelta

from analytics_engine import classifier as C
from analytics_engine import sla_risk as S


def test_template_and_suggestions():
    assert C.template_of("Garbage not collected near the bus stand") == "garbage not collected"
    texts = ["Garbage not collected for days", "Streetlight not working at night", "Pothole on main road"] * 5
    labels = ["garbage", "streetlight", "pothole"] * 5
    model = C.train(texts, labels)
    top = C.suggest(model, "chetta teeyatledu, dustbin full")
    assert top[0]["category"] == "garbage" and top[0]["probability"] > top[1]["probability"]
    assert len(top) == 3 and abs(sum(s["probability"] for s in C.suggest(model, "x", k=20)) - 1) < 1e-6


def test_external_set_and_vocabulary_do_not_overlap():
    ext, _ = C.external_set()
    vocab, _ = C.vocabulary()
    assert len(ext) == 60 and not {t.lower() for t in ext} & {v.lower() for v in vocab}


def _rows():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = []
    for i in range(200):
        created = start + timedelta(hours=12 * i)
        ward = 1 + i % 4
        slow = ward == 4  # ward 4 is always late
        rows.append({"code": f"C{i}", "created_at": created, "due_at": created + timedelta(hours=24),
                     "resolved_at": created + timedelta(hours=40 if slow else 10), "is_overdue": slow,
                     "status": "Closed", "category": "pothole" if i % 2 else "garbage", "department": "roads",
                     "ward": ward, "source": "Web Portal", "rain_3day": 0})
    return rows


CATS = {"pothole": {"sla_hours": 24, "safety": False}, "garbage": {"sla_hours": 24, "safety": False}}


def test_backlog_counts_open_work_at_arrival():
    df = S.frame(_rows()[:3], CATS, datetime(2026, 2, 1, tzinfo=UTC))
    assert list(df["dept_backlog"]) == [0, 0, 0]  # each finished before the next arrived (10 h < 12 h)
    assert list(df["late"]) == [False, False, False]


def test_model_learns_a_slow_ward_and_explains_it():
    df = S.frame(_rows(), CATS, datetime(2026, 6, 1, tzinfo=UTC))
    models, split, best = S.evaluate(df)
    assert best["rocAuc"] > 0.9 and split["test"] == 40
    bundle = S.fit(df, best["model"])
    p, reasons, method = S.explain(bundle, df[df["ward"] == 4].head(1))
    assert p > 0.8 and reasons[0]["feature"] == "Ward" and reasons[0]["direction"] == "raises risk"
    assert S.level(p) == "High"
