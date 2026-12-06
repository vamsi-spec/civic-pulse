"""Working-day deadlines, escalation levels and the SLA report builder (pure Python, phase P3)."""

from datetime import UTC, datetime, timedelta

import pytest

from analytics_engine import sla
from analytics_engine.sla_report import summarise, to_pdf, to_xlsx

IST = sla.IST


def test_sunday_is_skipped():
    saturday_6pm = datetime(2026, 11, 7, 18, 0, tzinfo=IST)
    # 6 h left on Saturday, Sunday does not count, 18 h on Monday
    assert sla.add_working_hours(saturday_6pm, 24) == datetime(2026, 11, 9, 18, 0, tzinfo=IST)


def test_holiday_is_skipped():
    monday_noon = datetime(2027, 1, 25, 12, 0, tzinfo=IST)  # 26 Jan 2027 (Republic Day) is a Tuesday
    assert sla.add_working_hours(monday_noon, 24) == datetime(2027, 1, 27, 12, 0, tzinfo=IST)


def test_custom_holiday_and_workdays():
    cal = {"workdays": [0, 1, 2, 3, 4], "holidays": ["2026-12-25"]}  # Mon–Fri, Christmas off (a Friday)
    thursday_noon = datetime(2026, 12, 24, 12, 0, tzinfo=IST)
    assert sla.add_working_hours(thursday_noon, 24, cal) == datetime(2026, 12, 28, 12, 0, tzinfo=IST)


def test_safety_runs_round_the_clock():
    saturday_6pm = datetime(2026, 11, 7, 18, 0, tzinfo=IST)
    assert sla.add_working_hours(saturday_6pm, 6, safety=True) == saturday_6pm + timedelta(hours=6)
    no_24x7 = {"safetyRoundTheClock": False}
    assert sla.add_working_hours(saturday_6pm, 12, no_24x7, safety=True) == datetime(2026, 11, 9, 6, 0, tzinfo=IST)


def test_working_hours_between_is_the_inverse():
    start = datetime(2026, 11, 6, 9, 30, tzinfo=UTC)
    for hours in (1, 7.5, 30, 100):
        end = sla.add_working_hours(start, hours)
        assert sla.working_hours_between(start, end) == pytest.approx(hours)
        assert end.tzinfo == UTC  # the answer keeps the caller's time zone
    assert sla.working_hours_between(end, start) == pytest.approx(-100)


def test_invalid_workdays_fall_back_to_every_day():
    start = datetime(2026, 11, 8, 10, 0, tzinfo=IST)  # a Sunday
    assert sla.add_working_hours(start, 5, {"workdays": [9], "holidays": []}) == start + timedelta(hours=5)


def test_escalation_levels():
    rules = {"level2AfterHours": 24, "level3AfterHours": 72}
    assert [sla.escalation_level(h, rules) for h in (-5, 0, 0.1, 23.9, 24, 71, 72, 500)] == [0, 0, 1, 1, 2, 2, 3, 3]


def _row(i, now, **extra):
    due = now - timedelta(days=5) + timedelta(hours=i * 10)
    row = {"code": f"CP-{i}", "category": "pothole", "categoryName": "Pothole", "department": "roads",
           "departmentName": "Roads", "ward": 1 + i % 2, "wardName": "W", "status": "Closed",
           "created_at": due - timedelta(days=2), "due_at": due, "resolved_at": due - timedelta(hours=1),
           "resolution_hours": 47.0, "escalation_level": 0, "rating": 4, "reopen_count": 0}
    return {**row, **extra}


def test_report_numbers_and_files():
    now = datetime(2026, 11, 30, 12, tzinfo=UTC)
    rows = [_row(0, now), _row(1, now, resolved_at=now - timedelta(days=4), rating=2, reopen_count=1),
            _row(2, now, status="Open", resolved_at=None, resolution_hours=None, rating=None, escalation_level=3),
            _row(3, now, status="Merged")]
    rep = summarise(rows, now=now, start=now - timedelta(days=30), end=now)
    o = rep["overall"]
    assert (o["total"], o["resolved"], o["open"], o["onTime"]) == (3, 2, 1, 1)
    assert o["breached"] == 2 and o["level3"] == 1 and o["reopened"] == 1 and o["avgRating"] == 3
    assert rep["breaches"][0]["code"] == "CP-2"  # longest overdue first
    assert to_xlsx(rep)[:2] == b"PK" and to_pdf(rep)[:4] == b"%PDF"
