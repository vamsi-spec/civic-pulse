"""
Deadlines on a working calendar (production phase P3).

A complaint's deadline is its category's SLA hours counted only on working days: Sundays and listed holidays do not
count (the clock stops at midnight and starts again at the next working midnight). Public-safety complaints run
round the clock. Time spent "On Hold" (waiting for the citizen) is added back when the complaint resumes.

Pure Python: no Django, so it is unit-tested directly.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
# Monday = 0 … Sunday = 6. Fixed-date national holidays are listed by default; the admin adds the rest each year.
DEFAULT_CALENDAR = {
    "workdays": [0, 1, 2, 3, 4, 5],
    "holidays": ["2026-01-26", "2026-08-15", "2026-10-02", "2027-01-26", "2027-08-15", "2027-10-02"],
    "safetyRoundTheClock": True,
}


def normalise(calendar):
    cal = {**DEFAULT_CALENDAR, **(calendar or {})}
    workdays = {int(d) for d in cal["workdays"] if 0 <= int(d) <= 6} or set(range(7))
    holidays = set()
    for h in cal["holidays"]:
        try:
            holidays.add(date.fromisoformat(str(h)[:10]))
        except ValueError:
            continue
    return workdays, holidays, bool(cal.get("safetyRoundTheClock", True))


def is_working_day(day, calendar=None):
    workdays, holidays, _ = normalise(calendar)
    return day.weekday() in workdays and day not in holidays


def _next_midnight(t):
    local = t.astimezone(IST)
    return datetime(local.year, local.month, local.day, tzinfo=IST) + timedelta(days=1)


def add_working_hours(start, hours, calendar=None, *, safety=False):
    """The moment `hours` working hours after `start` (an aware datetime)."""
    workdays, holidays, safety_24x7 = normalise(calendar)
    if hours <= 0:
        return start
    if (safety and safety_24x7) or (len(workdays) == 7 and not holidays):
        return start + timedelta(hours=hours)
    remaining, t = timedelta(hours=hours), start
    for _ in range(3660):  # at most ten years of days: protects against a calendar with no working days
        day = t.astimezone(IST).date()
        midnight = _next_midnight(t)
        if day.weekday() in workdays and day not in holidays:
            step = min(remaining, midnight - t)
            t += step
            remaining -= step
            if remaining <= timedelta(0):
                return t.astimezone(start.tzinfo)
        else:
            t = midnight
    raise ValueError("The calendar has no working days.")


def working_hours_between(start, end, calendar=None, *, safety=False):
    """Working hours from `start` to `end` (negative if end is earlier)."""
    if end < start:
        return -working_hours_between(end, start, calendar, safety=safety)
    workdays, holidays, safety_24x7 = normalise(calendar)
    if (safety and safety_24x7) or (len(workdays) == 7 and not holidays):
        return (end - start).total_seconds() / 3600
    total, t = timedelta(0), start
    while t < end:
        midnight = min(_next_midnight(t), end)
        day = t.astimezone(IST).date()
        if day.weekday() in workdays and day not in holidays:
            total += midnight - t
        t = midnight
    return total.total_seconds() / 3600


# ---------------------------------------------------------------- escalation ladder
DEFAULT_ESCALATION = {"level2AfterHours": 24, "level3AfterHours": 72}
LEVELS = {1: "ward officer", 2: "department head", 3: "commissioner"}


def escalation_level(hours_past_due, rules=None):
    """0 before the deadline; 1 once past it; 2 and 3 after the configured extra hours."""
    r = {**DEFAULT_ESCALATION, **(rules or {})}
    if hours_past_due <= 0:
        return 0
    if hours_past_due >= float(r["level3AfterHours"]):
        return 3
    if hours_past_due >= float(r["level2AfterHours"]):
        return 2
    return 1
