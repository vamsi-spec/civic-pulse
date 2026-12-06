"""
Settings-driven workflow rules (P3): the working calendar, deadlines, escalation thresholds and who is told.

Admins edit them on the Settings page; they are stored in SystemConfig "default" under
    slaCalendar  {workdays: [0..6], holidays: ["2026-10-02", ...], safetyRoundTheClock: true}
    escalation   {enabled: true, level2AfterHours: 24, level3AfterHours: 72}
"""

from analytics_engine import sla
from apps.accounts.models import User
from apps.core.models import SystemConfig

R = User.Role
REOPEN_DAYS = 7  # a citizen may say "not fixed" up to 7 days after the complaint was resolved or closed


def calendar():
    return {**sla.DEFAULT_CALENDAR, **(SystemConfig.current().get("slaCalendar") or {})}


def escalation_rules():
    return {"enabled": True, **sla.DEFAULT_ESCALATION, **(SystemConfig.current().get("escalation") or {})}


def deadline(start, category, *, safety=False, cal=None):
    """When a complaint filed at `start` falls due: the category's SLA counted in working hours."""
    cal = calendar() if cal is None else cal
    return sla.add_working_hours(start, category.sla_hours, cal, safety=safety or category.is_safety)


def ward_officers(c):
    if c.officer_id and c.officer.is_active:
        return [c.officer]
    return list(User.objects.filter(role=R.OFFICER, is_active=True, wards=c.ward_id))


def department_heads(department_id):
    """Level 2: the department head's account, or else the department's reviewers."""
    from apps.core.models import Department

    dept = Department.objects.filter(pk=department_id).select_related("head_user").first()
    if dept and dept.head_user_id and dept.head_user.is_active:
        return [dept.head_user]
    return list(User.objects.filter(role=R.REVIEWER, is_active=True, department_id=department_id))


def commissioners():
    return list(User.objects.filter(role=R.COMMISSIONER, is_active=True))


def recipients(c, level):
    if level <= 1:
        return ward_officers(c)
    if level == 2:
        return department_heads(c.department_id)
    return commissioners()


def reporters(c):
    """Everyone who reported this issue: the complaint's citizen and the citizens of reports merged into it."""
    from .models import Complaint

    people = [c.citizen] if c.citizen_id else []
    merged = Complaint.objects.filter(duplicate_of=c, citizen__isnull=False).select_related("citizen")
    return people + [m.citizen for m in merged]
