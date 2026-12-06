"""
Complaint workflow. Every change goes through these functions so that the rules, the timeline
(StatusEvent) and the audit log always stay in step.
"""

import logging
import re
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max, Sum
from django.utils import timezone

from analytics_engine import priority, safety, sla
from analytics_engine.geo import WardLocator
from apps.accounts.models import User
from apps.core import clock
from apps.core.audit import record
from apps.core.models import SystemConfig
from apps.geo.models import Ward, WeatherDay
from apps.intelligence.models import Alert
from apps.notifications.services import notify

from . import rules
from .models import Complaint, StatusEvent

S = Complaint.Status
R = User.Role
log = logging.getLogger("civicpulse.complaints")

# Which status may follow which.
TRANSITIONS = {
    S.OPEN: {S.ASSIGNED, S.IN_PROGRESS, S.ON_HOLD, S.MERGED},
    S.ASSIGNED: {S.ASSIGNED, S.IN_PROGRESS, S.ON_HOLD, S.OPEN, S.MERGED},
    S.IN_PROGRESS: {S.RESOLVED, S.ASSIGNED, S.ON_HOLD},
    S.ON_HOLD: {S.OPEN, S.ASSIGNED, S.IN_PROGRESS},
    S.RESOLVED: {S.CLOSED, S.REOPENED, S.IN_PROGRESS},
    S.CLOSED: {S.REOPENED},
    S.REOPENED: {S.ASSIGNED, S.IN_PROGRESS},
    S.MERGED: set(),
}
# Which status each role may set (admins may set any allowed transition).
ROLE_TARGETS = {
    R.FIELD: {S.IN_PROGRESS, S.RESOLVED, S.ON_HOLD},
    R.REVIEWER: {S.CLOSED, S.REOPENED, S.IN_PROGRESS},
    R.OFFICER: {S.OPEN, S.ASSIGNED, S.IN_PROGRESS, S.ON_HOLD, S.RESOLVED, S.REOPENED, S.MERGED},
}


class WorkflowError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def next_code(model, prefix, width):
    """Next free code such as CP-AP-02310 or AL-094."""
    nums = [int(m.group(1)) for code in model.objects.filter(code__startswith=prefix).values_list("code", flat=True)
            if (m := re.fullmatch(re.escape(prefix) + r"(\d+)", code))]
    return f"{prefix}{(max(nums, default=0) + 1):0{width}d}"


def add_event(c, status, user, note, at=None):
    return StatusEvent.objects.create(complaint=c, status=status, at=at or clock.now(), by=user,
                                      by_name=user.full_name, note=note[:255])


# ------------------------------------------------------------------ create
def ward_for(lat, lng):
    from apps.geo import spatial

    if spatial.has_postgis():  # phase P6: one indexed query instead of loading all 98 ward shapes
        number = spatial.ward_at(lat, lng)
    else:
        number = WardLocator(Ward.objects.values_list("number", "boundary")).find(lat, lng)
    if number is None:
        raise WorkflowError("This location is outside the GVMC wards. Pick a point inside Visakhapatnam.")
    return Ward.objects.get(number=number)


def weather_context(day):
    today = WeatherDay.objects.filter(date=day).first()
    three = WeatherDay.objects.filter(date__gt=day - timedelta(days=3), date__lte=day).aggregate(s=Sum("rainfall_mm"))
    return {
        "rainfall_mm_day": today.rainfall_mm if today else None,
        "rainfall_mm_3day": three["s"],
        "temp_max_c": today.temp_max_c if today else None,
    }


def raise_safety_alert(c, reason):
    for _ in range(3):
        try:
            with transaction.atomic():
                return Alert.objects.create(
                    code=next_code(Alert, "AL-", 3), type=Alert.Type.SAFETY, complaint=c, created_at=c.created_at,
                    reason=reason[:255], sla_hours=c.category.sla_hours,
                )
        except IntegrityError:  # two alerts at the same moment took the same code; try the next one
            continue
    raise WorkflowError("Could not create the safety alert. Please try again.", 500)


def create_complaint(*, request, category, description, lat, lng, address="", photo=None, source=None,
                     citizen_name=None, citizen_phone=None):
    user = request.user
    ward = ward_for(lat, lng)
    now = clock.now()
    weights = SystemConfig.current().get("weights") or priority.DEFAULT_WEIGHTS
    max_density = Ward.objects.aggregate(m=Max("density"))["m"] or 1
    keyword_rules = safety.match(description)
    is_safety = category.is_safety or bool(keyword_rules)

    comps = priority.components(severity=category.severity, sla_hours=category.sla_hours, density=ward.density,
                                max_density=max_density)
    value = priority.score(comps, weights)
    is_citizen = user.role == R.CITIZEN
    officer = User.objects.filter(role=R.OFFICER, is_active=True, wards=ward).order_by("id").first()

    for _ in range(3):
        try:
            with transaction.atomic():
                c = Complaint(
                    code=next_code(Complaint, "CP-AP-", 5), category=category, department=category.department,
                    description=description, lat=lat, lng=lng, ward=ward,
                    address=address or f"{ward.name}, Visakhapatnam",
                    citizen=user if is_citizen else None,
                    citizen_name=user.full_name if is_citizen else (citizen_name or "Walk-in citizen"),
                    citizen_phone=user.phone if is_citizen else (citizen_phone or ""),
                    source=source or (Complaint.Source.WEB_PORTAL if is_citizen else Complaint.Source.WARD_SECRETARIAT),
                    status=S.OPEN, officer=officer, created_at=now,
                    due_at=rules.deadline(now, category, safety=is_safety),
                    priority_components=comps, priority_score=value, priority=priority.band(value, safety=is_safety),
                    is_safety=is_safety, ward_population=ward.population, ward_density=ward.density,
                    is_synthetic=False, **weather_context(timezone.localdate(now)),
                )
                if photo is not None:
                    c.photo.save(photo.name, photo, save=False)
                c.save()
                break
        except IntegrityError:
            continue
    else:
        raise WorkflowError("Could not create the complaint. Please try again.", 500)

    add_event(c, "Submitted", user, f"Received via {c.source}", at=now)
    if is_safety:
        why = "safety category" if category.is_safety else "keyword match: " + ", ".join(keyword_rules)
        raise_safety_alert(c, f"{category.name} – {why}")
    record(request, "Complaint submitted", "Complaint", c.code, f"{c.code}: {category.name} in {ward.name}")
    notify([officer], "new", f"New complaint {c.code} in {ward.name}", f"{category.name}: {description[:200]}",
           complaint=c)
    received = ("received", {"category": category.name})
    if is_citizen:
        notify([user], "status", f"{c.code} received", f"We have registered your {category.name} complaint.",
               complaint=c, sms=received)
    elif c.citizen_phone:  # filed for a walk-in citizen who has no account: text the number they gave
        from apps.notifications.outbox import queue_sms

        queue_sms(to=c.citizen_phone, template="received", complaint=c, event_key=f"received:{c.code}",
                  values={"code": c.code, "category": category.name,
                          "link": f"{settings.FRONTEND_URL.rstrip('/')}/app/track?id={c.code}"})
    try:
        from apps.intelligence.jobs import detect_duplicates_for  # jobs imports this module, so import late

        detect_duplicates_for(c)
    except Exception:  # a failed duplicate check must never lose the citizen's complaint
        log.exception("duplicate check failed for %s", c.code)
    try:
        from apps.intelligence.jobs import detect_recurrence_for

        detect_recurrence_for(c)
    except Exception:
        log.exception("repeat-complaint check failed for %s", c.code)
    return c


# ------------------------------------------------------------------ status, assign, escalate
def change_status(*, request, complaint, status, note=""):
    user = request.user
    with transaction.atomic():
        c = Complaint.objects.select_for_update().get(pk=complaint.pk)
        old = c.status
        if status not in S.values:
            raise WorkflowError(f"Unknown status '{status}'.")
        if status not in TRANSITIONS[old]:
            raise WorkflowError(f"A complaint that is {old} cannot be changed to {status}.")
        if user.role != R.ADMIN:
            if status not in ROLE_TARGETS.get(user.role, set()):
                raise WorkflowError(f"Your role cannot mark a complaint as {status}.", 403)
            if user.role == R.FIELD and c.assigned_to_id != user.id:
                raise WorkflowError("This job is not assigned to you.", 403)
            if user.role == R.REVIEWER and user.department_id and c.department_id != user.department_id:
                raise WorkflowError(f"{c.code} belongs to {c.department_id}; you review {user.department_id}.", 403)
        if status == S.ASSIGNED and not c.assigned_to_id:
            raise WorkflowError("Assign a field worker first (use the Assign action).")
        if status == S.ON_HOLD and len(note.strip()) < 5:
            raise WorkflowError("Say what the complaint is waiting for (at least 5 characters).")

        now = clock.now()
        extra = ""
        if status == S.ON_HOLD:
            c.on_hold_since = now
        elif old == S.ON_HOLD:  # resuming: the time spent waiting is added to the deadline
            cal = rules.calendar()
            paused = max(0.0, sla.working_hours_between(c.on_hold_since or now, now, cal, safety=c.is_safety))
            c.paused_hours = round(c.paused_hours + paused, 2)
            c.due_at = sla.add_working_hours(c.due_at, paused, cal, safety=c.is_safety)
            c.on_hold_since = None
            extra = f" (deadline moved by {paused:.1f} working hours on hold)"
        if status == S.REOPENED:  # a fresh deadline and a fresh escalation ladder
            c.due_at = rules.deadline(now, c.category, safety=c.is_safety)
            c.escalation_level, c.escalated_at, c.is_escalated = 0, None, False
            c.reopen_count += 1
        c.status = status
        if status == S.RESOLVED:
            c.resolved_at = now
            c.resolution_hours = round((now - c.created_at).total_seconds() / 3600, 1)
        elif status == S.CLOSED:
            c.closed_at = now
        elif status in (S.REOPENED, S.IN_PROGRESS, S.OPEN):
            c.resolved_at = c.closed_at = c.resolution_hours = None
        if c.is_open:
            c.is_overdue = c.due_at < now
        c.save()
        add_event(c, status, user, (note or f"Status changed to {status}") + extra, at=now)
        details = f"{c.code}: {old} → {status}" + (f" – {note}" if note else "") + extra
        record(request, "Status changed", "Complaint", c.code, details)
    status_notices(c, status, note)
    return c


CITIZEN_NOTICES = {  # status: (title, body, SMS template or None)
    S.IN_PROGRESS: ("Work started on {code}", "A field team is working on your complaint.", None),
    S.ON_HOLD: ("{code} is waiting for information", "{note}", "on_hold"),
    S.RESOLVED: ("{code} marked as fixed", "If it is not fixed, you can say so within 7 days from the tracking page.",
                 "resolved"),
    S.CLOSED: ("{code} closed", "Please rate the work. If it is not fixed, you can reopen it within 7 days.", "closed"),
    S.REOPENED: ("{code} reopened", "Your complaint has been reopened and will be worked on again.", "reopened"),
}


def status_notices(c, status, note=""):
    """Tell every reporter about the steps they care about, and the field worker about a reopen."""
    if status in CITIZEN_NOTICES:
        title, body, sms = CITIZEN_NOTICES[status]
        notify(rules.reporters(c), "status", title.format(code=c.code), body.format(note=note or ""), complaint=c,
               sms=(sms, {}) if sms else None)
    if status == S.REOPENED and c.assigned_to_id:
        notify([c.assigned_to], "reopen", f"{c.code} reopened", note or "Reviewer reopened the job.", complaint=c)


def find_field_worker(ref):
    qs = User.objects.filter(role=R.FIELD, is_active=True)
    ref = str(ref).strip()
    worker = qs.filter(full_name__iexact=ref).first() or qs.filter(staff_code__iexact=ref).first()
    if worker is None and ref.isdigit():
        worker = qs.filter(pk=int(ref)).first()
    if worker is None:
        raise WorkflowError(f"No active field worker called '{ref}'.")
    return worker


def assign(*, request, complaint, staff):
    user = request.user
    worker = find_field_worker(staff)
    with transaction.atomic():
        c = Complaint.objects.select_for_update().get(pk=complaint.pk)
        if c.status in (S.RESOLVED, S.CLOSED, S.MERGED):
            raise WorkflowError(f"A complaint that is {c.status} cannot be assigned.")
        previous = c.assigned_to
        if worker.department_id and worker.department_id != c.department_id:
            raise WorkflowError(f"{worker.full_name} works in {worker.department_id}; this complaint belongs to "
                                f"{c.department_id}.")
        old = c.status
        c.assigned_to = worker
        c.status = S.ASSIGNED
        if user.role == R.OFFICER and not c.officer_id:
            c.officer = user
        c.save()
        add_event(c, S.ASSIGNED, user, f"Assigned to {worker.full_name}")
        details = f"{c.code}: {old} → Assigned to {worker.full_name}"
        record(request, "Complaint assigned", "Complaint", c.code, details)
    notify([worker], "assigned", f"New job {c.code}", f"{c.category.name} at {c.address}", complaint=c)
    if previous and previous.id != worker.id:
        notify([previous], "assigned", f"{c.code} reassigned", f"Moved to {worker.full_name}.", complaint=c)
    if old != S.ASSIGNED:
        notify(rules.reporters(c), "status", f"{c.code} assigned", "A field team has been assigned to your complaint.",
               complaint=c, sms=("assigned", {}))
    return c


def escalate(*, request, complaint, reason=""):
    """Manual escalation: a ward officer raises it to the department head (level 2); senior staff to level 3."""
    user = request.user
    target = 2 if user.role in (R.OFFICER, R.ADMIN) else 3
    with transaction.atomic():
        c = Complaint.objects.select_for_update().select_related("category", "ward").get(pk=complaint.pk)
        if c.status in (S.CLOSED, S.MERGED):
            raise WorkflowError(f"A complaint that is {c.status} cannot be escalated.")
        old = c.escalation_level
        level = max(old, target)
        c.priority = Complaint.Priority.HIGH
        c.is_escalated = True
        c.escalation_level, c.escalated_at = level, clock.now()
        c.save(update_fields=["priority", "is_escalated", "escalation_level", "escalated_at", "updated_at"])
        who = sla.LEVELS[level]
        note = (reason or f"Escalated to the {who}") + f" (level {level})"
        add_event(c, "Escalated", user, note)
        record(request, "Complaint escalated", "Complaint", c.code, f"{c.code}: {note}")
    for step in range(max(old, 1) + 1, level + 1):
        notify(rules.recipients(c, step), "escalation", f"{c.code} escalated to you (level {step})",
               f"{c.category.name} in {c.ward.name}: {note}", complaint=c)
    return c
