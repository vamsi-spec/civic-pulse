"""
Turns Complaint rows into the exact JSON shape of the demo's complaints.json,
so every existing screen works with live data without changes.
"""

from datetime import UTC

from apps.accounts.models import User

R = User.Role


def iso(value):
    """'2025-11-08T01:40:55.811Z' – UTC with milliseconds, like the demo files."""
    if value is None:
        return None
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def mask_phone(phone):
    digits = [ch for ch in phone if ch.isdigit()]
    return f"+91 ••••• ••{''.join(digits[-3:])}" if len(digits) >= 3 else ""


def can_see_personal(user, c):
    """Who may see the citizen's name and phone number."""
    if user.role in (R.ADMIN, R.OFFICER):
        return True
    if user.role == R.FIELD:
        return c.assigned_to_id == user.id
    if user.role == R.CITIZEN:
        return c.citizen_id == user.id
    return False  # reviewers and the commissioner work with the issue, not the person


def photo_of(c, request=None):
    if c.photo:
        url = c.photo.url
        return request.build_absolute_uri(url) if request else url
    return c.photo_url or f"/images/categories/{c.category_id}.svg"


def history_of(c, personal=True):
    def by(e):
        hide = not personal and e.by_name == c.citizen_name
        return "Citizen" if hide else e.by_name

    return [{"status": e.status, "at": iso(e.at), "by": by(e), "note": e.note} for e in c.history.all()]


def reopen_until(c):
    """Last moment the citizen may say "not fixed" (resolved or closed complaints only)."""
    from datetime import timedelta

    from .rules import REOPEN_DAYS

    done = c.closed_at or c.resolved_at
    if c.status not in ("Resolved", "Closed") or done is None:
        return None
    return iso(done + timedelta(days=REOPEN_DAYS))


def complaint_dict(c, *, user, request=None, hotspot=None, with_history=False):
    personal = can_see_personal(user, c)
    data = {
        "id": c.code,
        "category": c.category_id,
        "department": c.department_id,
        "description": c.description,
        "lat": c.lat,
        "lng": c.lng,
        "ward": c.ward_id,
        "wardName": c.ward.name,
        "address": c.address,
        "citizen": c.citizen_name if personal else "Citizen (name hidden)",
        "phone": c.citizen_phone if personal else mask_phone(c.citizen_phone),
        "source": c.source,
        "createdAt": iso(c.created_at),
        "dueAt": iso(c.due_at),
        "photo": photo_of(c, request),
        "assignedTo": c.assigned_to.full_name if c.assigned_to_id else None,
        "officer": c.officer.full_name if c.officer_id else None,
        "closedAt": iso(c.closed_at),
        "resolvedAt": iso(c.resolved_at),
        "status": c.status,
        "resolutionHours": c.resolution_hours,
        "overdue": c.is_overdue,
        "isOpen": c.is_open,
        "groupId": c.group.code if c.group_id else None,
        "reportCount": c.report_count,
        "priorityComponents": c.priority_components,
        "priorityScore": c.priority_score,
        "priority": c.priority,
        "safety": c.is_safety,
        "escalated": c.is_escalated,
        "escalationLevel": c.escalation_level,
        "escalatedAt": iso(c.escalated_at),
        "onHoldSince": iso(c.on_hold_since),
        "pausedHours": c.paused_hours,
        "rating": c.citizen_rating,
        "feedback": (c.citizen_feedback or None) if (personal or user.role != R.CITIZEN) else None,
        "reopenCount": c.reopen_count,
        "reopenUntil": reopen_until(c),
        "recurrenceOf": c.recurrence_of.code if c.recurrence_of_id else None,
        "duplicateOf": c.duplicate_of.code if c.duplicate_of_id else None,
        "hotspotId": hotspot,
        "isSynthetic": c.is_synthetic,
        "context": {
            "rainfallMmDay": c.rainfall_mm_day,
            "rainfallMm3Day": c.rainfall_mm_3day,
            "tempMaxC": c.temp_max_c,
            "wardPopulation": c.ward_population,
            "wardDensity": c.ward_density,
        },
        "photoCredit": c.photo_credit or None,
    }
    if with_history:
        data["history"] = history_of(c, personal)
    return data


def _photo(field, url, request):
    if field:
        return request.build_absolute_uri(field.url) if request else field.url
    return url or None


def evidence_dict(e, request=None):
    """Shape of the demo's evidence.json."""
    c = e.complaint
    return {
        "id": e.code, "complaintId": c.code, "category": c.category_id, "ward": c.ward_id, "wardName": c.ward.name,
        "staff": e.staff_name,
        "beforePhoto": _photo(e.before_photo, e.before_photo_url, request),
        "afterPhoto": _photo(e.after_photo, e.after_photo_url, request),
        "beforeAt": iso(e.before_at), "afterAt": iso(e.after_at),
        "gps": [e.gps_lat, e.gps_lng] if e.gps_lat is not None else None,
        "distanceFromComplaintM": e.distance_from_complaint_m,
        "checks": {"locationOk": e.location_ok, "timeOrderOk": e.time_order_ok, "exifPresent": e.exif_present},
        "notes": e.notes, "status": e.status, "reviewer": e.reviewer_name or None,
        "reviewedAt": iso(e.reviewed_at), "comment": e.review_comment or None,
        "beforeCredit": e.before_credit or None, "afterCredit": e.after_credit or None,
    }
