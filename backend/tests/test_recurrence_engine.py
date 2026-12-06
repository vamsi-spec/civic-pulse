from analytics_engine import recurrence as R

NEW = {"id": "n", "lat": 17.7000, "lng": 83.2000, "category": "garbage", "created_at": "2026-10-20T10:00:00Z"}


def closed(id_, lat=17.7002, lng=83.2000, category="garbage", closed_at="2026-10-10T10:00:00Z"):
    return {"id": id_, "lat": lat, "lng": lng, "category": category, "closed_at": closed_at}


def test_links_to_most_recent_closure_nearby():
    match = R.find_earlier(NEW, [closed("old", closed_at="2026-08-01T10:00:00Z"), closed("recent")])
    assert match["earlier"] == "recent" and match["gap_days"] == 10 and match["window"] == "30 days"
    assert 15 < match["distance_m"] < 30


def test_ignores_other_category_far_away_or_too_old():
    assert R.find_earlier(NEW, [closed("a", category="pothole")]) is None
    assert R.find_earlier(NEW, [closed("b", lat=17.71)]) is None  # ~1.1 km
    assert R.find_earlier(NEW, [closed("c", closed_at="2026-05-01T10:00:00Z")]) is None  # > 90 days
    assert R.find_earlier(NEW, [closed("d", closed_at="2026-10-25T10:00:00Z")]) is None  # closed after


def test_skips_reports_inside_a_hotspot():
    spot = {"lat": 17.7, "lng": 83.2, "radius_m": 200, "category": "garbage"}
    assert R.find_earlier(NEW, [closed("x")], hotspots=[spot]) is None
    assert R.find_earlier(NEW, [closed("x")], hotspot_member_ids={"x"}) is None


def test_window_labels():
    assert [R.window_label(g) for g in (3, 7, 8, 45, 120)] == ["7 days", "7 days", "30 days", "90 days", "90+ days"]
