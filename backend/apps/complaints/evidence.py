"""
Repair evidence: field staff upload a before and an after photo; a reviewer from the same department decides.

Automatic checks saved with each upload:
    location_ok    the GPS point is within 100 m of the complaint
    time_order_ok  the after-photo was taken after the before-photo
    exif_present   both photos carry camera metadata (a sign they came straight from a phone camera)
Times and location come from the photos' camera metadata when present, otherwise from the browser.
"""

from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction

from analytics_engine.geo import haversine_m
from apps.accounts.models import User
from apps.core import clock
from apps.core.audit import record

from .images import exif_time, process_photo
from .models import Complaint, Evidence
from .services import WorkflowError, change_status, next_code

S = Complaint.Status
R = User.Role
EV = Evidence.Status
MAX_EVIDENCE_BYTES = 15 * 1024 * 1024  # phone camera originals are often 4–10 MB
MAX_DISTANCE_M = 100

# reviewer decision → (evidence status, complaint status, default note)
DECISIONS = {
    EV.APPROVED: (S.CLOSED, "Verified with evidence"),
    EV.REOPENED: (S.REOPENED, "After-photo does not show a completed repair"),
    EV.MORE_REQUESTED: (S.IN_PROGRESS, "More evidence requested from field staff"),
}


def upload(*, request, complaint, before, after, before_at=None, after_at=None, gps_lat=None, gps_lng=None,
           notes=""):
    user = request.user
    if user.role != R.ADMIN and complaint.assigned_to_id != user.id:
        raise WorkflowError("This job is not assigned to you.", 403)
    if complaint.status == S.ASSIGNED:
        raise WorkflowError("Start the work first (mark the job In Progress).")
    if complaint.status not in (S.IN_PROGRESS, S.REOPENED):
        raise WorkflowError(f"Evidence cannot be added to a complaint that is {complaint.status}.")

    tz = ZoneInfo(settings.TIME_ZONE)
    try:
        before_file, before_exif = process_photo(before, f"{complaint.code}-before", MAX_EVIDENCE_BYTES)
        after_file, after_exif = process_photo(after, f"{complaint.code}-after", MAX_EVIDENCE_BYTES)
    except ValueError as exc:
        raise WorkflowError(str(exc)) from exc

    cam_before, cam_after = exif_time(before_exif.get("taken_at"), tz), exif_time(after_exif.get("taken_at"), tz)
    exif_present = bool(cam_before and cam_after)
    if exif_present:  # camera clock for both photos, so they are comparable
        before_at, after_at = cam_before, cam_after
    if gps_lat is None or gps_lng is None:
        for meta in (after_exif, before_exif):
            if "lat" in meta:
                gps_lat, gps_lng = meta["lat"], meta["lng"]
                break
    distance = haversine_m(gps_lat, gps_lng, complaint.lat, complaint.lng) if gps_lat is not None else None

    with transaction.atomic():
        ev = Evidence(
            code=next_code(Evidence, "EV-", 3), complaint=complaint, staff=user, staff_name=user.full_name,
            before_at=before_at, after_at=after_at, gps_lat=gps_lat, gps_lng=gps_lng,
            distance_from_complaint_m=round(distance) if distance is not None else None,
            location_ok=distance is not None and distance <= MAX_DISTANCE_M,
            time_order_ok=bool(before_at and after_at and after_at > before_at),
            exif_present=exif_present, notes=notes or "Work completed", status=EV.PENDING,
        )
        ev.before_photo.save(before_file.name, before_file, save=False)
        ev.after_photo.save(after_file.name, after_file, save=False)
        ev.save()
        if complaint.status == S.REOPENED:
            change_status(request=request, complaint=complaint, status=S.IN_PROGRESS, note="Repair work restarted")
        change_status(request=request, complaint=complaint, status=S.RESOLVED,
                      note="Work completed, evidence uploaded" + (f" – {notes}" if notes else ""))
        checks = ", ".join(f"{k} {'ok' if v else 'failed'}" for k, v in
                           (("location", ev.location_ok), ("time order", ev.time_order_ok), ("metadata", exif_present)))
        record(request, "Evidence uploaded", "Complaint", complaint.code, f"{ev.code} for {complaint.code}: {checks}")
    return ev


def decide(*, request, evidence, decision, comment=""):
    user = request.user
    if decision not in DECISIONS:
        raise WorkflowError(f"Decision must be one of: {', '.join(DECISIONS)}.")
    c = evidence.complaint
    if user.role == R.REVIEWER and user.department_id and c.department_id != user.department_id:
        raise WorkflowError(f"{c.code} belongs to {c.department_id}; you review {user.department_id}.", 403)
    if evidence.status != EV.PENDING:
        raise WorkflowError(f"This evidence was already reviewed ({evidence.status}).")
    if c.status != S.RESOLVED:
        raise WorkflowError(f"{c.code} is {c.status}, not waiting for review.")
    target, default_note = DECISIONS[decision]
    with transaction.atomic():
        evidence.status, evidence.reviewer, evidence.reviewer_name = decision, user, user.full_name
        evidence.reviewed_at, evidence.review_comment = clock.now(), comment
        evidence.save()
        change_status(request=request, complaint=c, status=target, note=comment or default_note)
        record(request, f"Evidence {decision.lower()}", "Complaint", c.code,
               f"{evidence.code} for {c.code}: {decision}" + (f" – {comment}" if comment else ""))
    return evidence
