"""
Hotspot detection.

DBSCAN (density-based clustering) groups complaints that are close together. It runs separately per
category, so a drain cluster and a garbage cluster at the same junction stay separate problems, and it
uses the haversine distance so eps is in metres. A simple 250 m grid count is the baseline to compare with.

Input points are dicts: {"id", "lat", "lng", "category", ...}. Nothing here touches the database.
"""

from collections import Counter, defaultdict
from math import cos, floor, radians

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.metrics import silhouette_score

from .geo import EARTH_RADIUS_M, haversine_m


def dbscan_clusters(points, eps_m=150, min_samples=5, per_category=True):
    """Return a list of clusters (lists of points) and the number of noise points."""
    groups = defaultdict(list)
    for p in points:
        groups[p["category"] if per_category else "all"].append(p)
    clusters, noise = [], 0
    for members in groups.values():
        if len(members) < min_samples:
            noise += len(members)
            continue
        coords = np.radians([[p["lat"], p["lng"]] for p in members])
        labels = DBSCAN(eps=eps_m / EARTH_RADIUS_M, min_samples=min_samples, metric="haversine",
                        algorithm="ball_tree").fit(coords).labels_
        noise += int((labels == -1).sum())
        for label in sorted(set(labels) - {-1}):
            clusters.append([members[i] for i in np.flatnonzero(labels == label)])
    clusters.sort(key=len, reverse=True)
    return clusters, noise


def silhouette(clusters):
    """Silhouette score of the clustered points (−1 to 1; higher means better separated clusters)."""
    if len(clusters) < 2:
        return None
    coords = np.radians([[p["lat"], p["lng"]] for c in clusters for p in c])
    labels = [i for i, c in enumerate(clusters) for _ in c]
    return round(float(silhouette_score(coords, labels, metric="haversine")), 2)


def describe(cluster):
    """Centre, radius and category mix of one cluster."""
    lat = sum(p["lat"] for p in cluster) / len(cluster)
    lng = sum(p["lng"] for p in cluster) / len(cluster)
    radius = max(haversine_m(lat, lng, p["lat"], p["lng"]) for p in cluster)
    mix = Counter(p["category"] for p in cluster)
    return {
        "center": [round(lat, 6), round(lng, 6)],
        "radius_m": max(round(radius), 50),
        "category_mix": dict(mix.most_common()),
        "dominant_category": mix.most_common(1)[0][0],
        "ward": Counter(p["ward"] for p in cluster).most_common(1)[0][0] if "ward" in cluster[0] else None,
    }


def grid_counts(points, cell_m=250, min_count=6, top=30):
    """Baseline: count complaints in square cells of cell_m metres and keep the busy cells."""
    if not points:
        return []
    mean_lat = sum(p["lat"] for p in points) / len(points)
    dlat = cell_m / 111_320
    dlng = cell_m / (111_320 * cos(radians(mean_lat)))
    cells = Counter((floor(p["lat"] / dlat), floor(p["lng"] / dlng)) for p in points)
    busy = [
        {"lat": round((i + 0.5) * dlat, 5), "lng": round((j + 0.5) * dlng, 5), "count": n}
        for (i, j), n in cells.items() if n >= min_count
    ]
    return sorted(busy, key=lambda c: -c["count"])[:top]


def recovered(known_groups, clusters, share=0.5):
    """How many known hotspots (sets of complaint ids) are found: a cluster holds at least `share` of
    the known members that are present in this run's points."""
    found = 0
    cluster_sets = [{p["id"] for p in c} for c in clusters]
    for members in known_groups:
        if members and any(len(members & c) >= share * len(members) for c in cluster_sets):
            found += 1
    return found


def grid_recovered(known_centres, cells, within_m=250):
    """Known hotspot counted as found by the grid if a busy cell centre lies within `within_m` metres."""
    return sum(
        1 for lat, lng in known_centres if any(haversine_m(lat, lng, c["lat"], c["lng"]) <= within_m for c in cells)
    )
