from analytics_engine import geo, priority, safety


def test_haversine_known_distance():
    # about 111 m per 0.001 degree of latitude
    assert 105 < geo.haversine_m(17.700, 83.300, 17.701, 83.300) < 117


def test_ward_locator():
    ring = [[83.2, 17.7], [83.3, 17.7], [83.3, 17.8], [83.2, 17.8], [83.2, 17.7]]
    square = {"type": "Polygon", "coordinates": [ring]}
    loc = geo.WardLocator([(1, square)])
    assert loc.find(17.75, 83.25) == 1
    assert loc.find(17.95, 83.25) is None
    # a point a few metres outside the boundary (a gap between simplified wards) still gets the nearest ward
    assert loc.find(17.8002, 83.25) == 1   # about 20 m north of the edge
    assert loc.find(17.8020, 83.25) is None  # about 220 m away: outside the city


def test_priority_matches_generator():
    # demo complaint: severity 1, population 0.54 → 38.1, Medium… but safety categories are always High
    comps = {"severity": 1, "overdue": 0, "recurrence": 0, "population": 0.54, "reports": 0}
    assert priority.score(comps) == 38.1
    assert priority.band(38.1) == "Medium"
    assert priority.band(38.1, safety=True) == "High"
    c = priority.components(severity=0.6, hours_past_due=72, sla_hours=72, density=5000, max_density=10000,
                            report_count=3)
    assert c == {"severity": 0.6, "overdue": 0.5, "recurrence": 0, "population": 0.5, "reports": 0.5}


def test_safety_keywords():
    assert safety.match("Manhole lid missing near school, very dangerous") == ["open manhole"]
    assert "exposed wire" in safety.match("Live wire hanging on the road after rain")
    assert safety.match("Garbage not collected for 3 days") == []


# ------------------------------------------------------------------ hotspots and duplicates (B4)
def _blob(prefix, lat, lng, n, category="pothole", spread=0.0002):
    return [{"id": f"{prefix}{i}", "lat": lat + spread * (i % 3), "lng": lng + spread * (i // 3),
             "category": category, "ward": 1} for i in range(n)]


def test_dbscan_finds_planted_blobs_and_ignores_scatter():
    from analytics_engine import hotspots as H

    blob_a = _blob("a", 17.70, 83.20, 8)
    blob_b = _blob("b", 17.75, 83.30, 6, category="garbage")
    scatter = [{"id": f"s{i}", "lat": 17.6 + i * 0.01, "lng": 83.1 + i * 0.01, "category": "pothole", "ward": 2}
               for i in range(10)]
    clusters, noise = H.dbscan_clusters(blob_a + blob_b + scatter, eps_m=150, min_samples=5)
    assert len(clusters) == 2 and noise == 10
    assert H.recovered([{p["id"] for p in blob_a}, {p["id"] for p in blob_b}], clusters) == 2
    assert H.silhouette(clusters) > 0.9
    info = H.describe(clusters[0])
    assert info["dominant_category"] == "pothole" and info["radius_m"] >= 50
    cells = H.grid_counts(blob_a + scatter, cell_m=250, min_count=6)
    assert len(cells) == 1 and cells[0]["count"] >= 6


def test_same_spot_different_category_is_not_one_cluster():
    from analytics_engine import hotspots as H

    mixed = _blob("p", 17.70, 83.20, 3) + _blob("g", 17.70, 83.20, 3, category="garbage")
    clusters, _ = H.dbscan_clusters(mixed, eps_m=150, min_samples=5)
    assert clusters == []  # 3 + 3 is below min_samples per category


def test_duplicate_scoring():
    from analytics_engine import duplicates as D

    items = [
        {"id": 1, "lat": 17.7000, "lng": 83.2000, "category": "pothole", "created_at": "2026-10-01T10:00:00Z",
         "description": "Deep pothole near the bus stop on main road"},
        {"id": 2, "lat": 17.7001, "lng": 83.2001, "category": "pothole", "created_at": "2026-10-01T16:00:00Z",
         "description": "Big pothole near bus stop main road"},
        {"id": 3, "lat": 17.7001, "lng": 83.2001, "category": "garbage", "created_at": "2026-10-01T16:00:00Z",
         "description": "Garbage near bus stop"},
        {"id": 4, "lat": 17.7300, "lng": 83.2000, "category": "pothole", "created_at": "2026-10-01T16:00:00Z",
         "description": "Deep pothole near the bus stop on main road"},
    ]
    pairs = D.find_pairs(items, max_distance_m=60, max_hours=120, min_score=0.4)
    assert [(p["a"], p["b"]) for p in pairs] == [(1, 2)]  # other category and 3 km away are not candidates
    assert 0.6 < pairs[0]["score"] <= 1 and pairs[0]["distance_m"] < 20
    assert D.prf(8, 10, 9) == {"precision": 0.8, "recall": 0.889, "f1": 0.842, "flagged": 10, "truePositives": 8,
                               "positives": 9}


def test_recommended_actions_rules():
    from analytics_engine.actions import recommend

    hotspots = [{"id": "HS-01", "ward": 3, "wardName": "W3", "dominantCategory": "garbage", "overdueCount": 5,
                 "openCount": 7, "count": 20}]
    alerts = [{"type": "Safety", "status": "New", "ward": 1, "wardName": "W1", "category": "open_manhole",
               "reason": "Open Manhole – safety category"}]
    out = recommend([], hotspots, alerts, [])
    assert [a["priority"] for a in out] == ["Critical", "High"]
    assert recommend([], hotspots, alerts, [], ward="3")[0]["type"] == "Hotspot"
