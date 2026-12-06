import json

from apps.accounts.permissions import IsAdmin
from apps.core.audit import record
from django.conf import settings
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.complaints.representation import iso
from apps.core import clock

from . import services
from .models import PrivacyRequest


def officer():
    return {"name": settings.GRIEVANCE_OFFICER_NAME, "designation": settings.GRIEVANCE_OFFICER_DESIGNATION,
            "email": settings.GRIEVANCE_OFFICER_EMAIL, "phone": settings.GRIEVANCE_OFFICER_PHONE,
            "address": settings.GRIEVANCE_OFFICER_ADDRESS}


@extend_schema(tags=["privacy"])
class PrivacyInfo(APIView):
    """What the privacy notice page needs: version, retention periods, grievance officer (no sign-in)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="Privacy notice facts and the grievance officer's contact", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response({"version": settings.PRIVACY_NOTICE_VERSION, "grievanceOfficer": officer(),
                         "retention": {"personalDetailsDaysAfterClosure": settings.PRIVACY_RETENTION_DAYS,
                                       "messageLogDays": settings.MESSAGE_RETENTION_DAYS,
                                       "notificationDays": settings.NOTIFICATION_RETENTION_DAYS},
                         "responseDays": PrivacyRequest.RESPONSE_DAYS})


@extend_schema(tags=["privacy"])
class Consent(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Accept the current privacy notice: {version}", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        if not services.accept(request, request.user, str(request.data.get("version", ""))):
            return Response({"detail": "The privacy notice has changed. Please read the current version.",
                             "version": settings.PRIVACY_NOTICE_VERSION}, status=400)
        return Response({"version": request.user.privacy_version, "acceptedAt": iso(request.user.privacy_accepted_at)})


@extend_schema(tags=["privacy"])
class MyData(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Download everything held about me (JSON file)", responses=OpenApiTypes.BINARY)
    def get(self, request):
        from apps.accounts.stepup import require_recent_sign_in

        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        data = services.export_for(request.user, request)
        record(request, "Personal data downloaded", "User", str(request.user.pk), "By the person themselves")
        resp = HttpResponse(json.dumps(data, ensure_ascii=False, indent=2), content_type="application/json")
        resp["Content-Disposition"] = f'attachment; filename="civicpulse-my-data-{clock.now():%Y-%m-%d}.json"'
        return resp


@extend_schema(tags=["privacy"])
class DeleteAccount(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Erase my account (citizens): {confirm: 'DELETE'}", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        from apps.accounts.stepup import require_recent_sign_in

        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        user = request.user
        if user.role != "citizen":
            return Response({"detail": "Staff accounts are closed by an administrator."}, status=403)
        if request.data.get("confirm") != "DELETE":
            return Response({"detail": "Type DELETE to confirm."}, status=400)
        return Response({"erased": True, **services.erase_account(request, user)})


def request_json(r, staff=False):
    data = {"id": r.id, "kind": r.kind, "kindLabel": r.get_kind_display(), "details": r.details,
            "status": r.status, "createdAt": iso(r.created_at), "dueAt": iso(r.due_at),
            "resolvedAt": iso(r.resolved_at), "response": r.response or None}
    if staff:
        data["person"] = (r.user.full_name or r.user.phone or r.user.email) if r.user_id else "(erased account)"
        data["overdue"] = r.status == "open" and r.due_at < clock.now()
    return data


@extend_schema(tags=["privacy"])
class Requests(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="My privacy requests (administrators: everyone's)", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        staff = request.user.role == "admin"
        qs = PrivacyRequest.objects.select_related("user")
        if not staff:
            qs = qs.filter(user=request.user)
        return Response({"requests": [request_json(r, staff) for r in qs[:500]]})

    @extend_schema(summary="Make a privacy request: {kind, details}", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        kind = str(request.data.get("kind", ""))
        details = str(request.data.get("details", "")).strip()[:2000]
        if kind not in PrivacyRequest.Kind.values:
            return Response({"detail": "Choose what the request is about."}, status=400)
        if kind != "access" and len(details) < 10:
            return Response({"detail": "Please describe the request (at least 10 characters)."}, status=400)
        r = PrivacyRequest.objects.create(user=request.user, kind=kind, details=details, created_at=clock.now())
        record(request, "Privacy request made", "PrivacyRequest", str(r.id), r.get_kind_display())
        from apps.notifications.services import notify

        from apps.accounts.models import User

        notify(User.objects.filter(role=User.Role.ADMIN, is_active=True), "privacy",
               f"Privacy request: {r.get_kind_display()}", f"Answer by {r.due_at:%d %b %Y}. {details[:200]}")
        return Response(request_json(r), status=201)


@extend_schema(tags=["privacy"])
class ResolveRequest(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Close a privacy request (admin): {status: done|refused, response}",
                   request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request, pk):
        from apps.accounts.stepup import require_recent_sign_in

        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        r = PrivacyRequest.objects.filter(pk=pk).select_related("user").first()
        if r is None:
            return Response({"detail": "Request not found."}, status=404)
        status_ = str(request.data.get("status", ""))
        response = str(request.data.get("response", "")).strip()
        if status_ not in ("done", "refused") or len(response) < 10:
            return Response({"detail": "Choose done or refused and write the answer (at least 10 characters)."},
                            status=400)
        r.status, r.response, r.resolved_at, r.handled_by = status_, response, clock.now(), request.user
        r.save()
        record(request, f"Privacy request {status_}", "PrivacyRequest", str(r.id), response[:200])
        if r.user_id:
            from apps.notifications.services import notify

            notify([r.user], "privacy", "Answer to your privacy request", response[:500])
        return Response(request_json(r, staff=True))
