"""
Issue relationships: which complaint types tend to appear together in the same place and time.

Association rules over "transactions" = the set of categories reported in one ward during one 14-day window.
    support(A→B)    share of ward-windows with both A and B
    confidence      P(B | A)
    lift            confidence / P(B); above 1 means they occur together more than by chance
Lag: on ward × week data, the lift of "B in week w+k given A in week w" for k = 0…3. The k with the highest
lift is the typical delay (for example blocked drains first, waterlogging a week later). Association is not
causation: rules are candidates for a field check, not proof.
"""

from collections import defaultdict
from datetime import datetime


def _dt(v):
    return v if isinstance(v, datetime) else datetime.fromisoformat(str(v).replace("Z", "+00:00"))


def transactions(items, start, days=14):
    """items: dicts with ward, category, created_at."""
    tx = defaultdict(set)
    for c in items:
        tx[(c["ward"], int((_dt(c["created_at"]) - start).days // days))].add(c["category"])
    return list(tx.values())


def lagged_lift(items, start, a, b, k):
    weeks = defaultdict(lambda: defaultdict(set))
    for c in items:
        weeks[c["ward"]][int((_dt(c["created_at"]) - start).days // 7)].add(c["category"])
    with_a = hits = total = with_b = 0
    for per_ward in weeks.values():
        last = max(per_ward)
        for w in range(0, last + 1 - k):
            has_a, has_b = a in per_ward.get(w, ()), b in per_ward.get(w + k, ())
            total += 1
            with_b += has_b
            if has_a:
                with_a += 1
                hits += has_b
    if not with_a or not with_b:
        return 0.0
    return (hits / with_a) / (with_b / total)


# min_support 0.02: with 98 real wards there are about four times more (and sparser) ward-windows than with 25
def rules(items, categories, start=None, window_days=14, min_support=0.02, min_lift=1.05, max_lag_weeks=3):
    items = list(items)
    if not items:
        return {"nodes": [], "rules": [], "transactions": 0, "windowDays": window_days, "unit": "ward"}
    start = start or min(_dt(c["created_at"]) for c in items)
    tx = transactions(items, start, window_days)
    n = len(tx)
    support = lambda s: sum(1 for t in tx if s <= t) / n  # noqa: E731
    single = {c: support({c}) for c in categories}
    out = []
    for a in categories:
        for b in categories:
            if a == b or not single[a] or not single[b]:
                continue
            s_ab = support({a, b})
            if s_ab <= min_support:
                continue
            conf = s_ab / single[a]
            lift = conf / single[b]
            if lift <= min_lift:
                continue
            lags = [lagged_lift(items, start, a, b, k) for k in range(max_lag_weeks + 1)]
            best = max(range(len(lags)), key=lambda k: lags[k])
            out.append({"from": a, "to": b, "support": round(s_ab, 3), "confidence": round(conf, 2),
                        "lift": round(lift, 2), "lagWeeks": best, "lagLifts": [round(x, 2) for x in lags]})
    out.sort(key=lambda r: -r["lift"])
    counts = defaultdict(int)
    for c in items:
        counts[c["category"]] += 1
    return {"nodes": [{"id": c, "count": counts[c]} for c in categories], "rules": out[:24], "transactions": n,
            "windowDays": window_days, "unit": "ward"}
