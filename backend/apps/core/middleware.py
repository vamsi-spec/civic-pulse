"""Request-level rules: admin network (production phase P7), request id, request log and metrics (phase P8)."""

import logging
import re
import time
import uuid

from django.http import HttpResponseForbidden

from apps.accounts.security import ADMIN_NETWORK_MESSAGE, admin_network_ok

from . import metrics
from .logjson import request_id

request_log = logging.getLogger("civicpulse.request")
REQUEST_ID_OK = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class AdminNetworkMiddleware:
    """Django's own admin site (/admin/) answers only on the allowed networks (ADMIN_ALLOWED_NETWORKS)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/admin/") and not admin_network_ok(request):
            return HttpResponseForbidden(ADMIN_NETWORK_MESSAGE)
        return self.get_response(request)


class RequestLogMiddleware:
    """Phase P8. Gives each request an id (Nginx's, or a new one), writes one log line per request and counts it
    for Prometheus. The id is returned in the X-Request-ID header and appears on every log line of the request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        rid = request.headers.get("X-Request-ID", "")
        if not REQUEST_ID_OK.match(rid):
            rid = uuid.uuid4().hex
        request.request_id = rid
        token = request_id.set(rid)
        started = time.monotonic()
        try:
            response = self.get_response(request)
            seconds = time.monotonic() - started
            response["X-Request-ID"] = rid
            if not request.path.startswith(metrics.NOT_COUNTED):
                group = metrics.group_of(request)
                metrics.observe(request.method, group, response.status_code, seconds)
                user = getattr(request, "user", None)
                signed_in = bool(user is not None and user.is_authenticated)
                request_log.log(
                    logging.WARNING if response.status_code >= 500 else logging.INFO, "request",
                    extra={"method": request.method, "path": request.path, "group": group,
                           "status": response.status_code, "ms": round(seconds * 1000, 1),
                           "user_id": user.pk if signed_in else None,
                           "role": getattr(user, "role", None) if signed_in else None})
            return response
        finally:
            request_id.reset(token)
