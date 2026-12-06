"""
Service fairness across wards: complaints per 1,000 residents, resolution time, overdue share, Gini
coefficients, and "possible blind spots" (wards that report little although need indicators are high).

A low complaint rate does not always mean fewer problems: it can mean residents report less. Blind-spot flags are
prompts for outreach or a field survey, not conclusions.
"""

from statistics import median


def gini(values):
    """0 = perfectly equal, 1 = one ward has everything (same formula as the demo generator)."""
    v = sorted(values)
    n, total = len(v), sum(v)
    if not n or not total:
        return 0.0
    return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(v)) / (n * total)


def ward_table(wards, complaints, recurrences_by_ward):
    """wards: dicts number, name, population, density, drainage_pct, road_density, source, source_date,
    missingness. complaints: dicts ward, resolution_hours, is_overdue (duplicates already removed)."""
    by_ward = {w["number"]: [] for w in wards}
    for c in complaints:
        by_ward.setdefault(c["ward"], []).append(c)
    rows = []
    for w in wards:
        mine = by_ward.get(w["number"], [])
        res = [c["resolution_hours"] for c in mine if c["resolution_hours"] is not None]
        rows.append({
            "ward": w["number"], "wardName": w["name"], "population": w["population"], "density": w["density"],
            "complaints": len(mine), "per1000": round(len(mine) / w["population"] * 1000, 2) if w["population"] else 0,
            "medianResolutionHours": round(median(res), 1) if res else 0,
            "overduePct": round(sum(1 for c in mine if c["is_overdue"]) / (len(mine) or 1) * 100, 1),
            "recurrences": recurrences_by_ward.get(w["number"], 0),
            "drainageCoveragePct": w.get("drainage_pct"), "roadDensityKmPerKm2": w.get("road_density"),
            "source": w.get("source") or "Demo complaints", "sourceDate": w.get("source_date") or "",
            "missingness": w.get("missingness") or "None",
        })
    avg_rate = sum(r["per1000"] for r in rows) / (len(rows) or 1)
    avg_density = sum(r["density"] for r in rows) / (len(rows) or 1)
    for r in rows:
        low_drainage = r["drainageCoveragePct"] is not None and r["drainageCoveragePct"] < 60
        r["blindSpot"] = r["per1000"] < avg_rate * 0.7 and (r["density"] > avg_density or low_drainage)
        r["flagReason"] = ("Low complaints per 1,000 residents despite high density / low drainage coverage"
                           if r["blindSpot"] else None)
    summary = {"giniPer1000": round(gini([r["per1000"] for r in rows]), 3),
               "giniResolution": round(gini([r["medianResolutionHours"] for r in rows]), 3),
               "avgPer1000": round(avg_rate, 2), "blindSpots": sum(1 for r in rows if r["blindSpot"])}
    return {"wards": rows, "summary": summary}
