"""
Metrics for Prometheus (production phase P8), served at /api/metrics/ in the Prometheus text format.

Request counts and response times are added up in one Redis hash, so every Gunicorn process counts into the same
totals (no extra library and no shared directory needed). Without Redis (tests, a quick laptop run) they are kept in
memory. Everything else is read when Prometheus asks, every 30 seconds: open and overdue complaints, the SMS outbox,
the job queue, when each background job last ran and how it went.

Nothing here may break a request: a Redis error only loses that request's count.
"""

import logging
import time
from datetime import datetime

from django.conf import settings

log = logging.getLogger("civicpulse.metrics")

KEY = "civicpulse:metrics:http"
BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)  # seconds; the service level is p95 < 0.5 s
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
NOT_COUNTED = ("/api/health/", "/api/metrics/")  # container health checks and Prometheus itself

_local = {}
_client = None


def _redis():
    global _client
    if not settings.REDIS_URL:
        return None
    if _client is None:
        import redis

        _client = redis.Redis.from_url(settings.REDIS_URL, socket_timeout=0.3, socket_connect_timeout=0.3)
    return _client


def reset():
    """Clear the request and sign-in counters (tests)."""
    _local.clear()
    _auth_local.clear()
    r = _redis()
    if r is not None:
        r.delete(KEY, AUTH_KEY)


def group_of(request):
    """A small, fixed set of labels: the first part of the API path of a route that exists (/api/complaints/... →
    complaints). Unknown addresses all count as 'unmatched', so scanning bots cannot create new labels."""
    if getattr(request, "resolver_match", None) is None:
        return "unmatched"
    parts = request.path.strip("/").split("/")
    if parts[0] == "api" and len(parts) > 1 and parts[1]:
        return parts[1][:24]
    return "admin" if parts[0] == "admin" else "other"


def observe(method, group, status, seconds):
    """Count one request."""
    method = method if method in METHODS else "OTHER"
    fields = {f"req|{method}|{status // 100}xx": 1, f"count|{group}": 1, f"sum|{group}": round(seconds, 6)}
    for b in BUCKETS:
        if seconds <= b:
            fields[f"bucket|{group}|{b}"] = 1
    try:
        r = _redis()
        if r is None:
            for k, v in fields.items():
                _local[k] = _local.get(k, 0) + v
            return
        pipe = r.pipeline(transaction=False)
        for k, v in fields.items():
            pipe.hincrbyfloat(KEY, k, v)
        pipe.execute()
    except Exception as exc:  # never fail a request because of a metric
        log.debug("metrics not recorded: %s", exc)


AUTH_KEY = "civicpulse:metrics:auth"
_auth_local = {}


def count_event(event):
    """Count a sign-in event (auth plan A3): login_ok, login_fail, locked, ip_blocked, otp_sent, otp_fail,
    challenge, reauth, recovery_code_used, session_revoked, stolen_token."""
    try:
        r = _redis()
        if r is None:
            _auth_local[event] = _auth_local.get(event, 0) + 1
        else:
            r.hincrby(AUTH_KEY, event, 1)
    except Exception as exc:
        log.debug("auth event not counted: %s", exc)


def _counters():
    r = _redis()
    if r is None:
        return dict(_local)
    return {k.decode(): float(v) for k, v in r.hgetall(KEY).items()}


# ---------------------------------------------------------------- text format
def _num(v):
    v = float(v)
    return str(int(v)) if v.is_integer() else repr(v)


def _labels(**kw):
    if not kw:
        return ""
    esc = {k: str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") for k, v in kw.items()}
    return "{" + ",".join(f'{k}="{v}"' for k, v in esc.items()) + "}"


class _Out:
    def __init__(self):
        self.lines = []

    def family(self, name, kind, help_text):
        self.lines += [f"# HELP {name} {help_text}", f"# TYPE {name} {kind}"]

    def sample(self, name, value, **labels):
        self.lines.append(f"{name}{_labels(**labels)} {_num(value)}")

    def text(self):
        return "\n".join(self.lines) + "\n"


def _http(out):
    c = _counters()
    out.family("civicpulse_http_requests_total", "counter", "API requests by method and status class.")
    for k, v in sorted(c.items()):
        if k.startswith("req|"):
            _, method, code = k.split("|")
            out.sample("civicpulse_http_requests_total", v, method=method, code=code)
    out.family("civicpulse_http_request_duration_seconds", "histogram", "API response time by area of the API.")
    groups = sorted(k.split("|", 1)[1] for k in c if k.startswith("count|"))
    for g in groups:
        for b in BUCKETS:
            out.sample("civicpulse_http_request_duration_seconds_bucket", c.get(f"bucket|{g}|{b}", 0), group=g, le=b)
        out.sample("civicpulse_http_request_duration_seconds_bucket", c[f"count|{g}"], group=g, le="+Inf")
        out.sample("civicpulse_http_request_duration_seconds_sum", c.get(f"sum|{g}", 0), group=g)
        out.sample("civicpulse_http_request_duration_seconds_count", c[f"count|{g}"], group=g)


def _complaints(out):
    from django.db.models import Count

    from apps.complaints.models import Complaint

    open_qs = Complaint.objects.filter(status__in=Complaint.OPEN_STATUSES)
    out.family("civicpulse_complaints_total", "counter", "Complaints ever received.")
    out.sample("civicpulse_complaints_total", Complaint.objects.count())
    out.family("civicpulse_complaints_open", "gauge", "Open complaints by status.")
    for row in open_qs.values("status").annotate(n=Count("id")).order_by("status"):
        out.sample("civicpulse_complaints_open", row["n"], status=row["status"])
    out.family("civicpulse_complaints_overdue", "gauge", "Open complaints past their deadline (SLA breaches).")
    out.sample("civicpulse_complaints_overdue", open_qs.filter(is_overdue=True).count())


def _outbox(out):
    from apps.notifications.models import Message
    from django.db.models import Count, Min
    from django.utils import timezone

    out.family("civicpulse_outbox_messages", "gauge", "SMS and email messages in the outbox by status.")
    for row in Message.objects.values("status").annotate(n=Count("id")).order_by("status"):
        out.sample("civicpulse_outbox_messages", row["n"], status=row["status"])
    oldest = Message.objects.filter(status=Message.Status.QUEUED, next_attempt_at__lte=timezone.now()).aggregate(
        t=Min("next_attempt_at"))["t"]
    out.family("civicpulse_outbox_oldest_due_seconds", "gauge",
               "How long the oldest message due for sending has waited.")
    out.sample("civicpulse_outbox_oldest_due_seconds", (timezone.now() - oldest).total_seconds() if oldest else 0)


def _privacy(out):
    from apps.privacy.models import PrivacyRequest
    from django.utils import timezone

    open_qs = PrivacyRequest.objects.filter(status=PrivacyRequest.Status.OPEN)
    out.family("civicpulse_privacy_requests_open", "gauge", "Open data-rights requests (DPDP).")
    out.sample("civicpulse_privacy_requests_open", open_qs.count())
    out.family("civicpulse_privacy_requests_overdue", "gauge", "Data-rights requests past their 90-day deadline.")
    out.sample("civicpulse_privacy_requests_overdue", open_qs.filter(due_at__lt=timezone.now()).count())


def _jobs(out):
    from apps.core.tasks import last_runs

    runs = {name: run for name, run in last_runs().items() if run}
    out.family("civicpulse_job_ok", "gauge", "1 if the job's last run succeeded, 0 if it failed.")
    for name, run in runs.items():
        out.sample("civicpulse_job_ok", 1 if run.get("status") == "ok" else 0, job=name)
    out.family("civicpulse_job_last_run_timestamp_seconds", "gauge", "When the job last finished (Unix time).")
    for name, run in runs.items():
        try:
            out.sample("civicpulse_job_last_run_timestamp_seconds", datetime.fromisoformat(run["at"]).timestamp(),
                       job=name)
        except (KeyError, TypeError, ValueError):
            pass
    out.family("civicpulse_job_duration_seconds", "gauge", "How long the job's last run took.")
    for name, run in runs.items():
        out.sample("civicpulse_job_duration_seconds", run.get("seconds") or 0, job=name)
    audit = (runs.get("audit_check") or {}).get("result")
    if isinstance(audit, dict) and "ok" in audit:
        out.family("civicpulse_audit_chain_ok", "gauge", "1 if last night's audit log check found the chain intact.")
        out.sample("civicpulse_audit_chain_ok", 1 if audit["ok"] else 0)


def _auth(out):
    from django.conf import settings as s

    from apps.accounts.abuse import sms_budget_used

    r = _redis()
    events = dict(_auth_local) if r is None else {k.decode(): int(v) for k, v in r.hgetall(AUTH_KEY).items()}
    out.family("civicpulse_auth_events_total", "counter", "Sign-in events (failures, locks, SMS codes sent, ...).")
    for event, n in sorted(events.items()):
        out.sample("civicpulse_auth_events_total", n, event=event)
    out.family("civicpulse_sms_budget_used", "gauge", "Sign-in texts sent today.")
    out.sample("civicpulse_sms_budget_used", sms_budget_used())
    out.family("civicpulse_sms_budget_limit", "gauge", "Sign-in texts allowed per day (SMS_DAILY_LIMIT).")
    out.sample("civicpulse_sms_budget_limit", s.SMS_DAILY_LIMIT)


def _queue(out):
    r = _redis()
    if r is None:
        return
    out.family("civicpulse_queue_length", "gauge", "Tasks waiting in the Celery queue.")
    out.sample("civicpulse_queue_length", r.llen("celery"), queue="celery")


def render():
    """The whole metrics page. A part that fails is left out and counted in civicpulse_metrics_errors."""
    out = _Out()
    started = time.monotonic()
    errors = 0
    for part in (_http, _complaints, _outbox, _privacy, _jobs, _queue, _auth):
        try:
            part(out)
        except Exception as exc:
            errors += 1
            log.warning("metrics part %s failed: %s", part.__name__, exc)
    out.family("civicpulse_metrics_errors", "gauge", "Parts of this page that could not be read.")
    out.sample("civicpulse_metrics_errors", errors)
    out.family("civicpulse_metrics_seconds", "gauge", "Time taken to build this page.")
    out.sample("civicpulse_metrics_seconds", round(time.monotonic() - started, 4))
    out.family("civicpulse_build_info", "gauge", "Running version and mode.")
    out.sample("civicpulse_build_info", 1, version=getattr(settings, "APP_VERSION", "dev"),
               mode=getattr(settings, "APP_MODE", "dev"))
    return out.text()
