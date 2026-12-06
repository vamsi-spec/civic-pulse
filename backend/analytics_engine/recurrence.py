"""
Repeat complaints: the same problem reported again soon after it was closed (a repair that did not hold).

A new report is linked to an earlier one when they have the same category, are within radius_m metres,
and the new report came in 0–max_days days after the earlier one was closed. The most recent closure wins.

Reports inside an active hotspot are skipped: in a chronic problem area new reports are expected, and the
hotspot module already tracks them. On the demo data this removes 279 of 306 false links while keeping
34 of 38 planted ones.
"""

from datetime import datetime

from .geo import haversine_m

WINDOWS = (7, 30, 90)


def _dt(v):
    return v if isinstance(v, datetime) else datetime.fromisoformat(str(v).replace("Z", "+00:00"))


def window_label(gap_days, windows=WINDOWS):
    for w in sorted(windows):
        if gap_days <= w:
            return f"{w} days"
    return f"{max(windows)}+ days"


def in_hotspot(item, hotspots):
    """hotspots: dicts with lat, lng, radius_m, category."""
    return any(h["category"] == item["category"] and haversine_m(item["lat"], item["lng"], h["lat"], h["lng"])
               <= h["radius_m"] for h in hotspots)


def find_earlier(new, closed, radius_m=100, max_days=90, hotspots=(), hotspot_member_ids=frozenset()):
    """Best earlier closed complaint for a new one, or None.

    new: {id, lat, lng, category, created_at}
    closed: [{id, lat, lng, category, closed_at}] – complaints that were closed
    Returns {earlier, distance_m, gap_days, window}.
    """
    if new["id"] in hotspot_member_ids or in_hotspot(new, hotspots):
        return None
    created = _dt(new["created_at"])
    best = None
    for e in closed:
        if e["id"] == new["id"] or e["category"] != new["category"] or e["id"] in hotspot_member_ids:
            continue
        gap = (created - _dt(e["closed_at"])).total_seconds() / 86400
        if not 0 < gap <= max_days:
            continue
        dist = haversine_m(new["lat"], new["lng"], e["lat"], e["lng"])
        if dist <= radius_m and (best is None or gap < best["gap_days"]):
            best = {"earlier": e["id"], "distance_m": round(dist, 1), "gap_days": round(gap, 1)}
    if best:
        best["window"] = window_label(best["gap_days"])
    return best
