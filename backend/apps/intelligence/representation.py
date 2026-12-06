"""Alerts, duplicate pairs and hotspots in the demo JSON shapes (alerts.json, duplicates.json, hotspots.json)."""

from apps.complaints.representation import iso


def alert_dict(a, now):
    c = a.complaint
    ward = a.ward if a.ward_id else (c.ward if c else None)
    data = {
        "id": a.code, "type": a.type, "complaintId": c.code if c else None, "hotspotId": a.hotspot_code or None,
        "category": a.category_id or (c.category_id if c else None),
        "ward": ward.number if ward else None, "wardName": ward.name if ward else None,
        "createdAt": iso(a.created_at), "reason": a.reason, "status": a.status, "slaHours": a.sla_hours,
        "handledBy": a.handled_by.full_name if a.handled_by_id else None, "handledAt": iso(a.handled_at),
    }
    if a.type == "Overdue" and c:
        data["overdueHours"] = round((now - c.due_at).total_seconds() / 3600)
    return data


def duplicate_dict(d):
    a, b = d.complaint_a, d.complaint_b
    return {
        "id": d.code, "a": a.code, "b": b.code, "category": a.category_id, "ward": a.ward_id,
        "wardName": a.ward.name, "distanceM": round(d.distance_m), "timeGapHours": d.time_gap_hours,
        "textSimilarity": d.text_similarity, "score": d.score, "groundTruth": d.ground_truth or None,
        "status": d.status, "reviewedBy": d.reviewed_by.full_name if d.reviewed_by_id else None,
    }


def hotspot_dict(h, run):
    return {
        "id": h.code, "ward": h.ward_id, "wardName": h.ward.name if h.ward_id else None,
        "center": [h.center_lat, h.center_lng], "radiusM": round(h.radius_m), "count": h.count,
        "openCount": h.open_count, "overdueCount": h.overdue_count, "dominantCategory": h.dominant_category_id,
        "categoryMix": h.category_mix, "earliestDue": iso(h.earliest_due), "avgPriority": h.avg_priority,
        "trend": h.trend, "memberIds": [m.code for m in h.members.all()],
        "method": run.method, "eps": run.eps_m, "minSamples": run.min_samples,
    }


def hotspots_payload(run):
    if run is None:
        return {"hotspots": [], "gridBaseline": [], "metrics": {}, "run": None}
    spots = run.hotspots.select_related("ward").prefetch_related("members")
    return {
        "hotspots": [hotspot_dict(h, run) for h in spots],
        "gridBaseline": run.grid_baseline,
        "metrics": run.metrics,
        "run": {"id": run.id, "at": iso(run.created_at), "method": run.method, "windowDays": run.window_days,
                "plantedGroundTruth": run.is_ground_truth},
    }


def recurrence_dict(r):
    """Shape of the demo's recurrences.json."""
    e, later = r.earlier, r.later
    return {
        "id": r.code, "earlierId": e.code, "laterId": later.code, "category": later.category_id,
        "ward": later.ward_id, "wardName": later.ward.name, "distanceM": round(r.distance_m),
        "gapDays": round(r.gap_days), "window": r.window, "earlierClosedAt": iso(e.closed_at),
        "laterCreatedAt": iso(later.created_at), "department": later.department_id, "rationale": r.rationale,
        "reviewStatus": r.review_status, "reviewedBy": r.reviewed_by.full_name if r.reviewed_by_id else None,
    }
