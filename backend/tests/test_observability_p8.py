"""Production phase P8: request ids, JSON logs, Prometheus metrics, error-report scrubbing."""

import json
import logging

import pytest
from django.test import override_settings

from apps.core import errors, metrics
from apps.core.logjson import JsonFormatter, request_id
from apps.core.tasks import record

TOKEN = "test-metrics-token-123"


@pytest.fixture(autouse=True)
def _fresh_metrics(settings):
    settings.REDIS_URL = ""  # count in memory: the Docker test run must not mix with the live server's counters
    metrics.reset()
    yield
    metrics.reset()


def scrape(client, token=TOKEN):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    return client.get("/api/metrics/", **headers)


# ---------------------------------------------------------------- request id
def test_every_response_has_a_request_id(db, client):
    r = client.get("/api/public/privacy/")
    assert len(r["X-Request-ID"]) >= 8


def test_request_id_from_nginx_is_kept(db, client):
    r = client.get("/api/public/privacy/", HTTP_X_REQUEST_ID="abcdef0123456789abcdef0123456789")
    assert r["X-Request-ID"] == "abcdef0123456789abcdef0123456789"


def test_strange_request_id_is_replaced(db, client):
    r = client.get("/api/public/privacy/", HTTP_X_REQUEST_ID="<script>alert(1)</script>")
    assert r["X-Request-ID"] != "<script>alert(1)</script>" and r["X-Request-ID"].isalnum()


# ---------------------------------------------------------------- logs
def test_json_log_line_has_fields_and_request_id():
    token = request_id.set("req-12345678")
    try:
        rec = logging.makeLogRecord({"name": "civicpulse.request", "levelname": "INFO", "levelno": 20,
                                     "msg": "request", "args": (), "status": 201, "ms": 12.5,
                                     "request": object()})
        line = json.loads(JsonFormatter().format(rec))
    finally:
        request_id.reset(token)
    assert line["level"] == "info" and line["logger"] == "civicpulse.request"
    assert line["request_id"] == "req-12345678" and line["status"] == 201 and line["ms"] == 12.5
    assert "request" not in line  # Django's request object is never dumped


def test_request_is_logged_without_query_string(db, client, caplog):
    with caplog.at_level(logging.INFO, logger="civicpulse.request"):
        client.get("/api/public/privacy/?phone=9876543210")
    rec = [r for r in caplog.records if r.name == "civicpulse.request"][-1]
    assert rec.path == "/api/public/privacy/" and rec.status == 200
    assert "9876543210" not in json.dumps({k: str(v) for k, v in vars(rec).items()})


def test_health_checks_are_not_logged_or_counted(db, client, caplog):
    with caplog.at_level(logging.INFO, logger="civicpulse.request"):
        client.get("/api/health/")
    assert not [r for r in caplog.records if r.name == "civicpulse.request"]
    assert not metrics._counters()


# ---------------------------------------------------------------- metrics
@override_settings(METRICS_TOKEN=TOKEN)
def test_metrics_need_the_token(db, client):
    assert scrape(client, token=None).status_code == 404
    assert scrape(client, token="wrong").status_code == 404
    r = scrape(client)
    assert r.status_code == 200 and r["Content-Type"].startswith("text/plain")


@override_settings(METRICS_TOKEN="")
def test_metrics_off_without_token_in_production(db, client):
    assert scrape(client, token=None).status_code == 404


@override_settings(METRICS_TOKEN=TOKEN)
def test_requests_are_counted_with_histogram(db, client):
    client.get("/api/public/privacy/")
    client.get("/api/public/privacy/")
    client.get("/api/no-such-thing/")
    text = scrape(client).content.decode()
    assert 'civicpulse_http_requests_total{method="GET",code="2xx"} 2' in text
    assert 'civicpulse_http_requests_total{method="GET",code="4xx"} 1' in text
    assert 'civicpulse_http_request_duration_seconds_count{group="public"} 2' in text
    assert 'civicpulse_http_request_duration_seconds_bucket{group="public",le="+Inf"} 2' in text
    assert 'group="no-such-thing"' not in text  # unknown addresses do not create labels
    assert 'civicpulse_http_request_duration_seconds_count{group="unmatched"} 1' in text


def test_histogram_buckets_are_cumulative():
    metrics.observe("GET", "complaints", 200, 0.3)
    c = metrics._counters()
    assert "bucket|complaints|0.25" not in c
    assert c["bucket|complaints|0.5"] == 1 and c["bucket|complaints|5.0"] == 1


@override_settings(METRICS_TOKEN=TOKEN)
def test_business_and_job_metrics(db, client, world):
    record("outbox", "ok", {"sent": 3}, 0.4)
    record("hotspots", "failed", "boom", 2.0)
    record("audit_check", "ok", {"ok": False, "checked": 10}, 1.0)
    text = scrape(client).content.decode()
    assert "civicpulse_complaints_total 3" in text
    assert 'civicpulse_complaints_open{status="Open"}' in text
    assert "civicpulse_complaints_overdue" in text
    assert 'civicpulse_job_ok{job="outbox"} 1' in text
    assert 'civicpulse_job_ok{job="hotspots"} 0' in text
    assert 'civicpulse_job_last_run_timestamp_seconds{job="outbox"}' in text
    assert "civicpulse_audit_chain_ok 0" in text
    assert "civicpulse_privacy_requests_overdue 0" in text
    assert "civicpulse_metrics_errors 0" in text


def test_metric_lines_are_valid_prometheus_text(db):
    metrics.observe("POST", "complaints", 201, 0.12)
    seen_types = set()
    for line in metrics.render().splitlines():
        if line.startswith("# TYPE"):
            name = line.split()[2]
            assert name not in seen_types, f"two TYPE lines for {name}"
            seen_types.add(name)
        elif line and not line.startswith("#"):
            name_part, value = line.rsplit(" ", 1)
            float(value)
            assert name_part.startswith("civicpulse_")


# ---------------------------------------------------------------- error reports
def test_error_reports_carry_no_personal_data():
    token = request_id.set("req-abcdefgh")
    try:
        event = errors.scrub({
            "request": {"url": "/api/complaints/", "data": {"phone": "9876543210"}, "cookies": {"sessionid": "x"},
                        "query_string": "phone=9876543210",
                        "headers": {"Authorization": "Bearer secret", "X-Real-IP": "1.2.3.4", "Accept": "json"}},
            "user": {"email": "a@b.in"},
        })
    finally:
        request_id.reset(token)
    text = json.dumps(event)
    for secret in ("9876543210", "secret", "1.2.3.4", "a@b.in", "sessionid"):
        assert secret not in text
    assert event["request"]["headers"] == {"Accept": "json"}
    assert event["tags"]["request_id"] == "req-abcdefgh"


def test_error_tracking_off_without_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert errors.init("production", "1.0.0") is False
