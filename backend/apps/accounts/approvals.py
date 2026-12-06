"""
Four-eyes rule (auth plan A4). With ADMIN_FOUR_EYES on (production), two actions need a second administrator:

* resetting the second step of an administrator or commissioner (a lost phone, or a takeover attempt);
* giving someone the administrator role.

The first administrator's request is stored as an AdminApproval; any *other* administrator (not the target either)
approves or rejects it within 24 hours. Every step is audited and the target is told by email.
"""

from datetime import timedelta

from apps.core.audit import record
from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from . import notices
from . import security as sec
from .models import AdminApproval, User
from .permissions import IsAdmin
from .stepup import require_recent_sign_in

VALID = timedelta(hours=24)
WAIT_MESSAGE = "A second administrator must approve this. They will find it under Users → Waiting for approval."


def needed(action, target):
    if not settings.ADMIN_FOUR_EYES:
        return False
    if action == AdminApproval.Action.RESET_FACTORS:
        return target.role in (User.Role.ADMIN, User.Role.COMMISSIONER)
    return action == AdminApproval.Action.MAKE_ADMIN


def ask(request, action, target, payload=None):
    now = timezone.now()
    approval = AdminApproval.objects.filter(action=action, target=target, decided_at__isnull=True,
                                            expires_at__gt=now).first()
    if approval is None:
        approval = AdminApproval.objects.create(action=action, target=target, payload=payload or {},
                                                requested_by=request.user, requested_at=now, expires_at=now + VALID)
        record(request, "Approval requested", "User", target.staff_code,
               f"{approval.get_action_display()}: {target.full_name}")
        notices.tell_admins("Waiting for your approval",
                            f"{request.user.full_name} asks: {approval.get_action_display()} ({target.full_name}).")
    return approval


def carry_out(request, approval):
    from .auth_views import sign_out_everywhere

    target = approval.target
    if approval.action == AdminApproval.Action.RESET_FACTORS:
        reset_second_step(request, target)
    elif approval.action == AdminApproval.Action.MAKE_ADMIN:
        target.role = User.Role.ADMIN
        target.department = None
        target.save(update_fields=["role", "department"])
        sign_out_everywhere(target, "role changed")
        record(request, "User updated", "User", target.staff_code, f"{target.full_name}: role → admin (approved)")
        notices.email_user(target, "made_admin", "CivicPulse: you are now an administrator",
                           "Your account was given the administrator role (approved by two administrators). "
                           "Please sign in again.")


def reset_second_step(request, target):
    from .auth_views import sign_out_everywhere

    sec.reset_factors(target)
    sign_out_everywhere(target, "second step reset")
    record(request, "Two-step sign-in reset", "User", target.staff_code, target.full_name)
    notices.email_user(target, "factors_reset", "CivicPulse: your second sign-in step was reset",
                       "An administrator removed your passkeys, authenticator app and recovery codes (for example "
                       "after a lost phone). Set up a new second step when you next sign in.")


def approval_dict(a):
    return {"id": a.id, "action": a.action, "label": a.get_action_display(),
            "target": {"staffCode": a.target.staff_code, "name": a.target.full_name, "role": a.target.role},
            "requestedBy": a.requested_by.full_name if a.requested_by else None,
            "requestedAt": a.requested_at.isoformat(), "expiresAt": a.expires_at.isoformat()}


@extend_schema(tags=["admin"])
class ApprovalList(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Requests waiting for a second administrator", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        qs = AdminApproval.objects.filter(decided_at__isnull=True, expires_at__gt=timezone.now()) \
            .select_related("target", "requested_by")
        return Response([approval_dict(a) | {"canDecide": a.requested_by_id != request.user.id
                                             and a.target_id != request.user.id} for a in qs])


@extend_schema(tags=["admin"])
class ApprovalDecision(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Approve or reject a request ({approve: true|false})", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request, pk):
        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        a = AdminApproval.objects.select_related("target").filter(pk=pk).first()
        if a is None or a.decided_at or a.expires_at <= timezone.now():
            return Response({"detail": "This request is no longer waiting (decided or expired)."}, status=404)
        if request.user.id in (a.requested_by_id, a.target_id):
            return Response({"detail": "A different administrator must decide this (not the one who asked, and "
                                       "not the person it is about)."}, status=403)
        approve = request.data.get("approve") is True
        a.decided_by, a.decided_at, a.approved = request.user, timezone.now(), approve
        a.save(update_fields=["decided_by", "decided_at", "approved"])
        record(request, "Approval given" if approve else "Approval refused", "User", a.target.staff_code,
               f"{a.get_action_display()}: {a.target.full_name}")
        if approve:
            carry_out(request, a)
        return Response(approval_dict(a) | {"approved": approve})
