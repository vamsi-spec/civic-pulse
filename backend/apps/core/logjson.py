"""
Structured logs (production phase P8): one JSON object per line, so Loki and Grafana can filter by level, logger,
request id or any extra field without parsing text.

    {"time": "2026-12-05T10:41:07.512+00:00", "level": "info", "logger": "civicpulse.request", "msg": "request",
     "request_id": "3f2c…", "method": "GET", "path": "/api/complaints/", "status": 200, "ms": 41.2, …}

Every line written while a request is being handled carries that request's id (also sent back in the X-Request-ID
header), so one id finds the Nginx line, the API line and any error report for the same request.
"""

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime

request_id = ContextVar("request_id", default="")

# attributes every LogRecord has; anything else on a record came from `extra=` and is written as its own field
_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}
_SKIP = {"request", "response"}  # Django passes the request object to django.request; never dump it


class JsonFormatter(logging.Formatter):
    def format(self, record):
        out = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        rid = request_id.get()
        if rid:
            out["request_id"] = rid
        for key, value in record.__dict__.items():
            if key not in _STANDARD and key not in _SKIP and not key.startswith("_") and key not in out:
                out[key] = value
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, default=str, ensure_ascii=False)


def logging_config(fmt="plain", level="INFO"):
    """Django LOGGING for the chosen format: 'json' in production, 'plain' for a person reading a terminal."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "plain": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
            "json": {"()": "apps.core.logjson.JsonFormatter"},
        },
        "handlers": {"console": {"class": "logging.StreamHandler", "formatter": fmt if fmt == "json" else "plain"}},
        "root": {"handlers": ["console"], "level": level},
        "loggers": {
            # every request already has its own line (civicpulse.request); Django adds only server errors
            "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
            "django.server": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        },
    }
