"""
Duplicate detection: two reports of the same problem.

1. Candidates: same category, within max_distance_m metres and max_hours of each other.
2. Score (0–1) = 0.4 × closeness in space + 0.3 × closeness in time + 0.3 × text similarity,
   where text similarity is TF-IDF cosine similarity of the descriptions (words and word pairs).
3. A pair is flagged for review when score ≥ min_score.

Tested on the demo data: a minimum text-similarity gate removed many true duplicates written in different
words, so text only contributes to the combined score.
"""

from datetime import datetime

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import BallTree

from .geo import EARTH_RADIUS_M

DEFAULTS = {"maxDistanceM": 60, "maxHours": 120, "minScore": 0.45}


def vectorizer(corpus):
    return TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1).fit(corpus)


def pair_score(distance_m, gap_hours, text_sim):
    return round(0.4 * (1 - min(distance_m, 100) / 100) + 0.3 * (1 - min(gap_hours, 168) / 168) + 0.3 * text_sim, 3)


def _hours(a, b):
    a = a if isinstance(a, datetime) else datetime.fromisoformat(str(a).replace("Z", "+00:00"))
    b = b if isinstance(b, datetime) else datetime.fromisoformat(str(b).replace("Z", "+00:00"))
    return abs((a - b).total_seconds()) / 3600


def find_pairs(items, max_distance_m=60, max_hours=120, min_score=0.45, vec=None):
    """All flagged pairs among items. items: dicts with id, lat, lng, category, created_at, description.
    Returns dicts sorted by score (highest first)."""
    if len(items) < 2:
        return []
    vec = vec or vectorizer([i["description"] for i in items])
    tfidf = vec.transform([i["description"] for i in items])
    coords = np.radians([[i["lat"], i["lng"]] for i in items])
    tree = BallTree(coords, metric="haversine")
    neighbours, dists = tree.query_radius(coords, r=max_distance_m / EARTH_RADIUS_M, return_distance=True)
    out = []
    for i, (js, ds) in enumerate(zip(neighbours, dists, strict=True)):
        a = items[i]
        for j, d in zip(js, ds, strict=True):
            if j <= i:
                continue
            b = items[j]
            if a["category"] != b["category"]:
                continue
            gap = _hours(a["created_at"], b["created_at"])
            if gap > max_hours:
                continue
            sim = float(tfidf[i].multiply(tfidf[j]).sum())
            dist_m = float(d) * EARTH_RADIUS_M
            score = pair_score(dist_m, gap, sim)
            if score >= min_score:
                first, second = (a, b) if str(a["created_at"]) <= str(b["created_at"]) else (b, a)
                out.append({"a": first["id"], "b": second["id"], "distance_m": round(dist_m, 1),
                            "gap_hours": round(gap, 1), "text_similarity": round(sim, 2), "score": score})
    return sorted(out, key=lambda p: -p["score"])


def candidates_for(new, others, max_distance_m=60, max_hours=120, min_score=0.45, vec=None):
    """Flagged pairs between one new report and existing ones (used when a complaint is submitted)."""
    pairs = find_pairs([new, *others], max_distance_m, max_hours, min_score, vec)
    return [p for p in pairs if new["id"] in (p["a"], p["b"])]


def prf(tp, flagged, positives):
    """Precision, recall and F1 from counts of true positives, flagged pairs and real positive pairs."""
    precision = tp / flagged if flagged else 0.0
    recall = tp / positives if positives else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3),
            "flagged": flagged, "truePositives": tp, "positives": positives}
