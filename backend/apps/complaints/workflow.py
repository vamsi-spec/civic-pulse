"""
Production workflow (phase P3): department transfer, citizen rating and "not fixed" reopen, notes and comments,
and the automatic escalation ladder (level 1 ward officer → 2 department head → 3 commissioner).

Like services.py, every step writes the timeline (StatusEvent), the audit log and notifications.
"""

import logging
from datetime import timedelta

from django.db import transaction

from analytics_engine import sla
from apps.accounts.models import User
from apps.core import clock
from apps.core.audit import record
from apps.core.models import AuditLog, Category
from apps.notifications.services import notify

from . import rules
from .models import Complaint, ComplaintNote, StatusEvent
from .representation import iso
from .services import WorkflowError, add_event

S = Complaint.Status
R = User.Role
SYSTEM = "CivicPulse (automatic)"
STAFF = (R.OFFICER, R.FIELD, R.REVIEWER, R.COMMISSIONER, R.ADMIN)
log = logging.getLogger("civicpulse.workflow")


def _rescore(c, now):
    from apps.intelligence.jobs import priority_context, rescore  # intelligence imports complaints: import late

    rescore(c, now=now, **priority_context())


# ------------------------------------------------------------------ transfer to another category / department
def transfer(*, request, complaint, category, reason):
    user = request.user
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise WorkflowError("Give a reason for the transfer (at least 5 characters).")
    new = Category.objects.filter(code=str(category).strip(), is_active=True).select_related("department").first()
    if new is None:
        raise WorkflowError(f"Unknown category '{category}'.")
    with transaction.atomic():
        c = Complaint.objects.select_for_update().select_related("category", "department", "ward").get(pk=complaint.pk)
        if not c.is_open:
            raise WorkflowError(f"A complaint that is {c.status} cannot be transferred.")
        if new.code == c.category_id:
            raise WorkflowError(f"{c.code} is already filed as {new.name}.")
        now = clock.now()
        old_cat, old_dept, old_worker = c.category, c.department, c.assigned_to
        moved = new.department_id != c.department_id
        c.category, c.department = new, new.department
        c.is_safety = c.is_safety or new.is_safety
        if moved:  # the old department's worker is taken off; the new department picks it up
            c.assigned_to = None
            if c.status in (S.ASSIGNED, S.IN_PROGRESS, S.ON_HOLD):
                c.status = S.OPEN
            c.on_hold_since = None
        cal = rules.calendar()
        c.due_at = sla.add_working_hours(rules.deadline(c.created_at, new, safety=c.is_safety, cal=cal),
                                         c.paused_hours, cal, safety=c.is_safety)
        c.is_overdue = c.due_at < now
        _rescore(c, now)
        c.save()
        where = f" ({old_dept.name} → {new.department.name})" if moved else ""
        note = f"{old_cat.name} → {new.name}{where}: {reason}"
        add_event(c, "Transferred", user, note, at=now)
        record(request, "Complaint transferred", "Complaint", c.code, f"{c.code}: {note}")
    notify(rules.reporters(c), "transfer", f"{c.code} moved to {new.department.name}",
           f"Your complaint is now handled as {new.name} by the {new.department.name} department.", complaint=c)
    if moved:
        notify(rules.department_heads(new.department_id), "transfer", f"{c.code} transferred to your department",
               note, complaint=c)
        if old_worker:
            notify([old_worker], "transfer", f"{c.code} taken off your list", note, complaint=c)
    return c


# ------------------------------------------------------------------ citizen: rating and "not fixed"
def _own(user, c):
    if user.role != R.CITIZEN or c.citizen_id != user.id:
        raise WorkflowError("Only the citizen who reported this complaint can do this.", 403)


def _finished_at(c):
    return c.closed_at or c.resolved_at


def rate(*, request, complaint, rating, feedback=""):
    user = request.user
    try:
        rating = int(rating)
    except (TypeError, ValueError):
        rating = 0
    if not 1 <= rating <= 5:
        raise WorkflowError("Rating must be a whole number from 1 to 5.")
    feedback = (feedback or "").strip()[:500]
    with transaction.atomic():
        c = Complaint.objects.select_for_update().get(pk=complaint.pk)
        _own(user, c)
        if c.status not in (S.RESOLVED, S.CLOSED):
            raise WorkflowError("You can rate the work once the complaint is resolved.")
        now = clock.now()
        c.citizen_rating, c.citizen_feedback, c.rated_at = rating, feedback, now
        c.save(update_fields=["citizen_rating", "citizen_feedback", "rated_at", "updated_at"])
        add_event(c, "Rated", user, f"{rating}/5" + (f" – {feedback}" if feedback else ""), at=now)
        record(request, "Complaint rated", "Complaint", c.code, f"{c.code}: {rating}/5")
    if rating <= 2:
        c.refresh_from_db()
        notify(rules.ward_officers(c), "rating", f"Low rating {rating}/5 on {c.code}", feedback, complaint=c)
    return c


def citizen_reopen(*, request, complaint, reason):
    user = request.user
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise WorkflowError("Tell us what is still wrong (at least 5 characters).")
    with transaction.atomic():
        c = Complaint.objects.select_for_update().select_related("category").get(pk=complaint.pk)
        _own(user, c)
        if c.status not in (S.RESOLVED, S.CLOSED):
            raise WorkflowError(f"A complaint that is {c.status} cannot be reopened.")
        now = clock.now()
        done = _finished_at(c)
        if done and now - done > timedelta(days=rules.REOPEN_DAYS):
            raise WorkflowError(f"Complaints can be reopened within {rules.REOPEN_DAYS} days of being fixed. "
                                "Please file a new complaint.")
        c.status = S.REOPENED
        c.resolved_at = c.closed_at = c.resolution_hours = None
        c.due_at = rules.deadline(now, c.category, safety=c.is_safety)
        c.is_overdue, c.escalation_level, c.escalated_at, c.is_escalated = False, 0, None, False
        c.reopen_count += 1
        c.paused_hours = 0
        c.save()
        add_event(c, S.REOPENED, user, f"Citizen says not fixed: {reason}", at=now)
        record(request, "Complaint reopened by citizen", "Complaint", c.code, f"{c.code}: {reason}")
    c.refresh_from_db()
    staff = rules.ward_officers(c) + ([c.assigned_to] if c.assigned_to_id else [])
    notify(staff, "reopen", f"{c.code} reopened by the citizen", reason, complaint=c)
    return c


# ------------------------------------------------------------------ notes and comments
def note_dict(n, viewer):
    staff_view = viewer.role != R.CITIZEN
    by_citizen = n.author_role == R.CITIZEN
    author = n.author_name if (staff_view or by_citizen) else (R(n.author_role).label if n.author_role in R.values
                                                               else "GVMC")
    return {"id": n.id, "text": n.text, "internal": n.internal, "author": author, "role": n.author_role,
            "at": iso(n.created_at), "mine": n.author_id == viewer.id}


def can_read_notes(user, c):
    if user.role == R.CITIZEN:
        return c.citizen_id == user.id
    return user.role in STAFF


def list_notes(user, c):
    if not can_read_notes(user, c):
        raise WorkflowError("You cannot see the notes on this complaint.", 403)
    qs = ComplaintNote.objects.filter(complaint=c)
    if user.role == R.CITIZEN:
        qs = qs.filter(internal=False)
    return [note_dict(n, user) for n in qs]


def add_note(*, request, complaint, text, internal=True):
    user = request.user
    text = (text or "").strip()
    if not 2 <= len(text) <= 1000:
        raise WorkflowError("A note must be 2 to 1000 characters.")
    if not can_read_notes(user, complaint):
        raise WorkflowError("You cannot comment on this complaint.", 403)
    internal = bool(internal) and user.role != R.CITIZEN  # citizens only write visible comments
    c = complaint
    n = ComplaintNote.objects.create(complaint=c, author=user, author_name=user.full_name, author_role=user.role,
                                     text=text, internal=internal, created_at=clock.now())
    kind = "internal note" if internal else "comment"
    record(request, f"Complaint {kind} added", "Complaint", c.code, f"{c.code}: {text[:120]}")
    staff = rules.ward_officers(c) + ([c.assigned_to] if c.assigned_to_id else [])
    staff = [u for u in staff if u.id != user.id]
    if user.role == R.CITIZEN:
        notify(staff, "note", f"Citizen replied on {c.code}", text, complaint=c)
    elif internal:
        notify(staff, "note", f"Note on {c.code} from {user.full_name}", text, complaint=c)
    else:
        notify(rules.reporters(c), "note", f"Message about your complaint {c.code}", text, complaint=c,
               sms=("message", {}))
        notify(staff, "note", f"{user.full_name} wrote to the citizen on {c.code}", text, complaint=c)
    return n


# ------------------------------------------------------------------ automatic escalation (worker, every 15 min)
def escalate_overdue(now=None):
    """Raise each overdue complaint to the level its lateness calls for; tell the people at each new level."""
    now = now or clock.now()
    cfg = rules.escalation_rules()
    if not cfg.get("enabled", True):
        return {"skipped": "escalation is turned off in Settings"}
    cal = rules.calendar()
    # Seeded demo history is left alone; real complaints (and everything in production) escalate.
    qs = (Complaint.objects.filter(status__in=Complaint.OPEN_STATUSES, due_at__lt=now, is_synthetic=False)
          .exclude(status=S.ON_HOLD).select_related("category", "department", "officer", "ward", "citizen"))
    raised = {1: 0, 2: 0, 3: 0}
    for c in qs.iterator(chunk_size=500):
        hours = sla.working_hours_between(c.due_at, now, cal, safety=c.is_safety)
        level = sla.escalation_level(hours, cfg)
        if level <= c.escalation_level:
            continue
        old = c.escalation_level
        with transaction.atomic():
            updated = Complaint.objects.filter(pk=c.pk, escalation_level=old).update(
                escalation_level=level, escalated_at=now, is_overdue=True,
                **({"is_escalated": True, "priority": Complaint.Priority.HIGH} if level >= 2 else {}))
            if not updated:  # someone else escalated it meanwhile
                continue
            who = sla.LEVELS[level]
            note = f"Level {level} – {who}: {hours:.0f} working hours past the deadline"
            StatusEvent.objects.create(complaint=c, status="Escalated", at=now, by=None, by_name=SYSTEM, note=note)
            AuditLog.objects.create(at=now, actor=None, actor_name=SYSTEM, role="", action="Complaint escalated",
                                    entity="Complaint", entity_id=c.code, details=f"{c.code}: {note}")
        raised[level] += 1
        c.escalation_level = level
        for step in range(old + 1, level + 1):
            notify(rules.recipients(c, step), "escalation", f"{c.code} escalated to you (level {step})",
                   f"{c.category.name} in {c.ward.name}: {note}", complaint=c)
        if level >= 2:
            notify(rules.reporters(c), "escalation", f"{c.code} escalated to the {who}",
                   "Your complaint is past its deadline, so it has been raised to a senior officer.", complaint=c)
    result = {"level1": raised[1], "level2": raised[2], "level3": raised[3]}
    if any(raised.values()):
        from apps.core.datacache import bump

        bump()
    log.info("escalation: %s", result)
    return result
