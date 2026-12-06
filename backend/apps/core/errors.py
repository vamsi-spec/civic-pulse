"""
Error tracking (production phase P8). With SENTRY_DSN set, unhandled errors in the API and in background jobs are
sent to Sentry or to a self-hosted GlitchTip (same protocol; docker-compose.monitoring.yml, profile "errors").

Personal data stays out of the reports: no request bodies, cookies, sign-in headers or user details. Each report is
tagged with the request id, so it can be matched with the log lines of the same request in Grafana.
"""

import os

DROP_HEADERS = {"authorization", "cookie", "x-csrftoken", "x-real-ip", "x-forwarded-for"}


def scrub(event, hint=None):
    """Remove anything that could identify a citizen before the report leaves the server."""
    from .logjson import request_id

    req = event.get("request") or {}
    for key in ("data", "cookies", "query_string", "env"):
        req.pop(key, None)
    headers = req.get("headers")
    if isinstance(headers, dict):
        req["headers"] = {k: v for k, v in headers.items() if k.lower() not in DROP_HEADERS}
    event.pop("user", None)
    rid = request_id.get()
    if rid:
        event.setdefault("tags", {})["request_id"] = rid
    return event


def init(app_mode, version):
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn,
        environment=app_mode,
        release=version,
        send_default_pii=False,
        max_request_body_size="never",
        traces_sample_rate=float(os.environ.get("SENTRY_TRACES_SAMPLE_RATE", "0")),
        before_send=scrub,
    )
    return True
