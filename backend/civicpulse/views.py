import hmac

from django.db import connection
from django.http import Http404, HttpResponse
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@extend_schema(tags=["system"], summary="Background jobs: last run of each (admin)")
@api_view(["GET"])
def jobs(request):
    """When each background job last ran and how it went (admin only, production phase P6)."""
    from django.conf import settings

    from apps.core.tasks import last_runs

    if not (request.user.is_authenticated and request.user.role == "admin"):
        return Response({"detail": "Administrators only."}, status=403)
    return Response({"runner": settings.JOB_RUNNER, "jobs": last_runs()})


@extend_schema(tags=["system"], summary="Check that the API and database are running")
@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    """Returns ok when Django is up and the database answers a simple query."""
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        database = "ok"
    except Exception as exc:  # report the problem instead of crashing
        database = f"error: {exc.__class__.__name__}"
    body = {"database": database}
    from django.conf import settings

    if settings.JOB_RUNNER == "celery":  # phase P6: the shared cache and job queue live in Redis
        from django.core.cache import cache

        try:
            cache.set("civicpulse:health", 1, 10)
            body["cache"] = "ok" if cache.get("civicpulse:health") == 1 else "error: no answer"
        except Exception as exc:
            body["cache"] = f"error: {exc.__class__.__name__}"
    status = "ok" if all(v == "ok" for v in body.values()) else "degraded"
    return Response(
        {"status": status, **body, "service": "civicpulse-api", "time": timezone.now().isoformat()},
        status=200 if status == "ok" else 503,
    )


def metrics(request):
    """Prometheus metrics (phase P8). Needs "Authorization: Bearer <METRICS_TOKEN>"; Nginx does not pass this
    address on, so only Prometheus inside the server can read it."""
    from django.conf import settings

    from apps.core import metrics as m

    token = settings.METRICS_TOKEN
    if not token and not settings.DEBUG:
        raise Http404
    if token:
        sent = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(sent.encode(), token.encode()):
            raise Http404  # do not reveal that the address exists
    return HttpResponse(m.render(), content_type="text/plain; version=0.0.4; charset=utf-8")
