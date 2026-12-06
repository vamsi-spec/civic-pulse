"""
Background jobs on Celery (production phase P6): the schedule, locks, retries, job status, the outbox sending
right after a change is saved, and the health check. Tests run without Redis (tasks run in-process).
"""

from datetime import timedelta

import pytest
from celery.schedules import crontab
from django.conf import settings
from django.core.cache import cache

from apps.core import tasks
from apps.notifications import channels, outbox
from apps.notifications.models import Message


def test_every_job_is_scheduled_like_before():
    s = settings.CELERY_BEAT_SCHEDULE
    assert set(s) == {"overdue", "escalation", "priority", "outbox", "hotspots", "forecasts", "ml", "digest",
                      "monthly_report", "audit_check", "retention", "accounts", "access_review"}
    assert s["overdue"]["schedule"] == crontab(minute="*/15")
    assert s["hotspots"]["schedule"] == crontab(hour=2, minute=0)
    assert s["forecasts"]["schedule"] == crontab(hour=3, minute=0, day_of_week="mon")
    assert s["monthly_report"]["schedule"] == crontab(hour=6, minute=0, day_of_month=1)
    assert s["outbox"]["schedule"] == 60.0
    registered = {t for t in tasks.overdue.app.tasks if t.startswith("civicpulse.")}
    assert {v["task"] for v in s.values()} <= registered


def test_a_job_runs_and_records_its_last_run(world):
    result = tasks.overdue.apply().get()
    assert "newlyOverdue" in result
    status = tasks.last_runs()["overdue"]
    assert status["status"] == "ok" and status["result"]["newlyOverdue"] == result["newlyOverdue"]


def test_a_running_job_is_not_started_twice(world):
    cache.add("civicpulse:lock:hotspots", "other-worker", 60)
    assert tasks.hotspots.apply().get() == {"skipped": "already running"}
    cache.delete("civicpulse:lock:hotspots")


def test_a_failing_job_is_retried_and_its_lock_released(world, monkeypatch):
    calls = []

    def broken():
        calls.append(1)
        raise RuntimeError("database restarting")

    monkeypatch.setattr("apps.intelligence.jobs.scan_overdue", broken)
    res = tasks.overdue.apply()  # eager: Celery runs the retries straight away
    assert res.failed() and len(calls) == 1 + tasks.overdue.max_retries
    assert tasks.last_runs()["overdue"]["status"] == "failed"
    assert cache.add("civicpulse:lock:overdue", 1, 5)  # the lock was released


def test_queued_message_is_sent_right_after_the_change_is_saved(world, settings,
                                                               django_capture_on_commit_callbacks):
    settings.JOB_RUNNER = "celery"  # as on a server with Redis; tasks still run in-process in tests
    with django_capture_on_commit_callbacks(execute=True):
        m = outbox.queue_sms(to="+91 98480 12345", template="closed", values={"code": "CP-AP-1", "link": "x"},
                             event_key="test:kick")
    m.refresh_from_db()
    assert m.status == Message.Status.SENT and m.attempts == 1


def test_deliver_one_skips_messages_that_are_not_due(world, monkeypatch):
    def down(*args):
        raise channels.SendError("Gateway HTTP 503")

    monkeypatch.setattr(channels, "send_sms", down)
    m = outbox.queue_sms(to="+91 98480 12345", template="closed", values={"code": "CP-AP-1", "link": "x"},
                         event_key="test:due")
    assert outbox.deliver_one(m.id) is False  # first attempt fails, next try in a minute
    m.refresh_from_db()
    assert m.attempts == 1 and m.status == "queued"
    assert outbox.deliver_one(m.id) is False  # not due yet: nothing is sent, the attempt count stays
    m.refresh_from_db()
    assert m.attempts == 1


def test_job_status_is_for_admins(world, login):
    assert login(world["officer"]).get("/api/health/jobs/").status_code == 403
    body = login(world["admin"]).get("/api/health/jobs/").json()
    assert body["runner"] in ("celery", "apscheduler") and "overdue" in body["jobs"]


def test_health_reports_the_cache_when_celery_is_used(db, api, settings):
    settings.JOB_RUNNER = "celery"
    body = api.get("/api/health/").json()
    assert body["status"] == "ok" and body["cache"] == "ok"


@pytest.mark.parametrize("name", tasks.JOB_NAMES)
def test_every_job_name_has_a_task(name):
    assert getattr(tasks, name).name == f"civicpulse.{name}"
    assert timedelta(seconds=tasks.LOCK_S.get(name, 900)) <= timedelta(hours=3)
