"""One function every app uses to write the audit log."""

from . import clock
from .models import AuditLog


def client_ip(request):
    if request is None:
        return None
    # Nginx sets X-Real-IP to the address it actually received the request from; a client can put anything in
    # X-Forwarded-For, so that header is used only when there is no proxy in front (development).
    real = request.META.get("HTTP_X_REAL_IP")
    if real:
        return real.strip()
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    return (forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")) or None


def record(request, action, entity, entity_id, details=""):
    """Append an audit row for the user making this request."""
    user = getattr(request, "user", None)
    signed_in = bool(user and user.is_authenticated)
    return AuditLog.objects.create(
        at=clock.now(),
        actor=user if signed_in else None,
        actor_name=user.full_name if signed_in else "system",
        role=user.role if signed_in else "",
        action=action,
        entity=entity,
        entity_id=str(entity_id),
        details=details,
        ip=client_ip(request),
    )
