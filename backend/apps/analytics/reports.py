"""SLA reports from the database (P3): on demand for any period, and the monthly one for the commissioner."""

import logging
from datetime import date, datetime, timedelta

from django.conf import settings
from django.core.mail import EmailMessage

from analytics_engine.sla import IST
from analytics_engine.sla_report import summarise, to_pdf
from apps.complaints.models import Complaint, StatusEvent
from apps.core import clock
from apps.core.models import AuditLog

log = logging.getLogger("civicpulse.reports")
FIELDS = {
    "code": "code", "category": "category_id", "categoryName": "category__name", "department": "department_id",
    "departmentName": "department__name", "ward": "ward_id", "wardName": "ward__name", "status": "status",
    "created_at": "created_at", "due_at": "due_at", "resolved_at": "resolved_at",
    "resolution_hours": "resolution_hours", "escalation_level": "escalation_level", "rating": "citizen_rating",
    "reopen_count": "reopen_count",
}


def day_start(d):
    return datetime(d.year, d.month, d.day, tzinfo=IST)


def report_for(start, end, *, department=None, wards=None, title="SLA performance"):
    """Complaints filed in [start, end), optionally one department or a set of wards."""
    qs = Complaint.objects.filter(created_at__gte=start, created_at__lt=end)
    if department:
        qs = qs.filter(department_id=department)
    if wards is not None:
        qs = qs.filter(ward_id__in=wards)
    keys, cols = zip(*FIELDS.items(), strict=True)
    rows = [dict(zip(keys, v, strict=True)) for v in qs.order_by().values_list(*cols)]
    # Reopening resets c.escalation_level to 0 for the new cycle; include historical escalation events for SLA counts.
    peak = {}
    for code, note in StatusEvent.objects.filter(complaint__in=qs, status="Escalated").values_list(
        "complaint__code", "note"
    ):
        low = note.lower()
        lvl = 3 if "level 3" in low else 2 if "level 2" in low else 1 if "level 1" in low else 0
        if lvl > peak.get(code, 0):
            peak[code] = lvl
    for r in rows:
        r["escalation_level"] = max(r["escalation_level"], peak.get(r["code"], 0))
    return summarise(rows, now=clock.now(), start=start, end=end, title=title)


def previous_month(now):
    first = now.astimezone(IST).date().replace(day=1)
    last_first = (first - timedelta(days=1)).replace(day=1)
    return day_start(last_first), day_start(first)


def month_range(text):
    """'2026-11' → (1 Nov 00:00 IST, 1 Dec 00:00 IST)."""
    y, m = (int(x) for x in text.split("-"))
    start = date(y, m, 1)
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return day_start(start), day_start(nxt)


def monthly_report(now=None):
    """Last month's report as a PDF, emailed to the commissioners and posted to their notifications."""
    from apps.complaints.rules import commissioners
    from apps.notifications.services import notify

    now = now or clock.now()
    start, end = previous_month(now)
    title = f"SLA performance – {start:%B %Y}"
    report = report_for(start, end, title=title)
    o = report["overall"]
    summary = (f"{o['total']} complaints, {o['resolved']} resolved, {o['onTimePct'] or 0}% on time, "
               f"{o['breached']} past deadline, {o['level3']} reached the commissioner.")
    people = commissioners()
    emails = [u.email for u in people if u.email and not u.email.endswith(".invalid")]
    emailed = 0
    if emails:
        msg = EmailMessage(f"CivicPulse – {title}", f"{summary}\n\nThe full report is attached.",
                           settings.DEFAULT_FROM_EMAIL, emails)
        if "console" not in settings.EMAIL_BACKEND:  # the console backend would print the whole PDF into the log
            msg.attach(f"civicpulse-sla-{start:%Y-%m}.pdf", to_pdf(report), "application/pdf")
        try:
            emailed = msg.send() and len(emails)
        except Exception:
            log.exception("monthly report email failed")
    notify(people, "report", title, summary, link=f"/app/reports?month={start:%Y-%m}")
    AuditLog.objects.create(at=now, actor=None, actor_name="CivicPulse (automatic)", role="",
                            action="Monthly report sent", entity="Report", entity_id=f"{start:%Y-%m}",
                            details=f"{summary} Emailed to {emailed} address(es).")
    return {"month": f"{start:%Y-%m}", "complaints": o["total"], "emailed": emailed, "notified": len(people)}
