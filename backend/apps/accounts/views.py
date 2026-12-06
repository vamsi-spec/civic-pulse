from apps.core.audit import record
from apps.core.modes import is_production
from django.conf import settings
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.complaints.representation import iso

from . import approvals
from .auth_views import issue_link, sign_out_everywhere
from .models import AdminApproval, OneTimeCode, User
from .permissions import IsAdmin, IsStaff
from .stepup import require_recent_sign_in


@extend_schema(tags=["admin"], summary="Staff accounts (same shape as the demo's users.json)")
class StaffList(APIView):
    def get_permissions(self):
        return [IsAdmin()] if self.request.method == "POST" else [IsStaff()]

    def get(self, request):
        qs = User.objects.exclude(role=User.Role.CITIZEN).prefetch_related("wards").order_by("staff_code", "id")
        if request.query_params.get("role"):
            qs = qs.filter(role=request.query_params["role"])
        return Response([staff_dict(u) for u in qs])

    @extend_schema(summary="Create a staff account (admin). New accounts get the demo password.",
                   request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        data = StaffInput(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        if v["role"] == User.Role.ADMIN and approvals.needed(AdminApproval.Action.MAKE_ADMIN, None):
            return Response({"role": ["Create the account with another role, then change it to administrator: a "
                                      "second administrator must approve that (four-eyes rule)."]}, status=400)
        if User.objects.filter(email__iexact=v["email"]).exists():
            return Response({"email": ["An account with this email already exists."]}, status=400)
        # Demo: the shared demo password. Production: no password; the person chooses one with a setup link.
        production = is_production()
        codes = [int(c[1:]) for c in
                 User.objects.filter(staff_code__regex=r"^U\d+$").values_list("staff_code", flat=True)]
        user = User.objects.create_user(
            email=v["email"], password=None if production else settings.DEMO_PASSWORD,
            full_name=v["name"], role=v["role"],
            phone=v.get("phone", ""), staff_code=f"U{max(codes, default=0) + 1:03d}",
            department_id=v.get("department") if v["role"] in (User.Role.FIELD, User.Role.REVIEWER) else None,
        )
        user.wards.set(v.get("wards", []))
        record(request, "User created", "User", user.staff_code,
               f"Created {user.get_role_display()} account for {user.full_name}")
        body = staff_dict(user)
        if production:  # emailed to the person and shown once to the admin (valid 72 hours)
            body["setupLink"] = issue_link(request, user, OneTimeCode.Purpose.SETUP)
        return Response(body, status=201)


class StaffInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=15, required=False, allow_blank=True)
    role = serializers.ChoiceField(choices=[r for r in User.Role.choices if r[0] != User.Role.CITIZEN])
    department = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    wards = serializers.ListField(child=serializers.IntegerField(), required=False)
    active = serializers.BooleanField(required=False)


def staff_dict(u):
    return {
        "id": u.staff_code or f"U{u.pk:03d}", "name": u.full_name, "role": u.role, "email": u.email,
        "phone": u.phone, "active": u.is_active, "lastLogin": iso(u.last_login),
        "wards": sorted(w.number for w in u.wards.all()), "department": u.department_id,
    }


@extend_schema(tags=["admin"])
class StaffDetail(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Update a staff account (admin): name, phone, role, department, wards, active",
                   request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def patch(self, request, staff_code):
        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        user = User.objects.exclude(role=User.Role.CITIZEN).filter(staff_code__iexact=staff_code).first()
        if user is None:
            return Response({"detail": f"No staff account {staff_code}."}, status=404)
        data = StaffInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        v, changed = data.validated_data, []
        if user == request.user and v.get("active") is False:
            return Response({"detail": "You cannot deactivate your own account."}, status=400)
        pending = None
        if v.get("role") == User.Role.ADMIN and user.role != User.Role.ADMIN and \
                approvals.needed(AdminApproval.Action.MAKE_ADMIN, user):
            pending = approvals.ask(request, AdminApproval.Action.MAKE_ADMIN, user)  # auth plan A4: four eyes
            v = {k: val for k, val in v.items() if k != "role"}
        for field, attr in (("name", "full_name"), ("phone", "phone"), ("role", "role"), ("active", "is_active")):
            if field in v and getattr(user, attr) != v[field]:
                setattr(user, attr, v[field])
                changed.append(field)
        if "active" in changed and not user.is_active:
            sign_out_everywhere(user)  # a deactivated account loses every open session at once
        if "email" in v and v["email"].lower() != user.email:
            if User.objects.filter(email__iexact=v["email"]).exclude(pk=user.pk).exists():
                return Response({"email": ["An account with this email already exists."]}, status=400)
            user.email = v["email"].lower()
            changed.append("email")
        if "department" in v or "role" in v:
            dept = v.get("department", user.department_id) or None
            user.department_id = dept if user.role in (User.Role.FIELD, User.Role.REVIEWER) else None
            changed.append("department")
        user.save()
        if "wards" in v:
            user.wards.set(v["wards"])
            changed.append("wards")
        record(request, "User updated", "User", user.staff_code,
               f"{user.full_name}: {', '.join(changed) or 'no change'}")
        if pending is not None:
            return Response({**staff_dict(user), "pendingApproval": pending.id, "detail": approvals.WAIT_MESSAGE},
                            status=202)
        return Response(staff_dict(user))


def staff_or_404(staff_code):
    return User.objects.exclude(role=User.Role.CITIZEN).filter(staff_code__iexact=staff_code).first()


@extend_schema(tags=["admin"])
class StaffSetupLink(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Send a new account setup link (also shown to the admin once)", request=None,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request, staff_code):
        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        user = staff_or_404(staff_code)
        if user is None:
            return Response({"detail": f"No staff account {staff_code}."}, status=404)
        link = issue_link(request, user, OneTimeCode.Purpose.SETUP)
        record(request, "Setup link sent", "User", user.staff_code, user.full_name)
        return Response({"setupLink": link, "email": user.email, "validHours": 72})


@extend_schema(tags=["admin"])
class StaffResetMfa(APIView):
    """For a staff member who lost their phone: two-step sign-in is switched off and they set it up again."""

    permission_classes = [IsAdmin]

    @extend_schema(summary="Reset a staff member's two-step sign-in", request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request, staff_code):
        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        user = staff_or_404(staff_code)
        if user is None:
            return Response({"detail": f"No staff account {staff_code}."}, status=404)
        # auth plan A4: passkeys, authenticator app and recovery codes all go; for an administrator or the
        # commissioner a second administrator must approve first (four-eyes rule)
        if approvals.needed(AdminApproval.Action.RESET_FACTORS, user):
            a = approvals.ask(request, AdminApproval.Action.RESET_FACTORS, user)
            return Response({**staff_dict(user), "pendingApproval": a.id, "detail": approvals.WAIT_MESSAGE},
                            status=202)
        approvals.reset_second_step(request, user)
        return Response(staff_dict(user))


@extend_schema(tags=["admin"])
class StaffReassignJobs(APIView):
    """Move a field worker's open jobs to a colleague (for example before deactivating the account)."""

    permission_classes = [IsAdmin]

    @extend_schema(summary="Move open jobs to another field worker of the same department",
                   request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request, staff_code):
        from apps.complaints.models import Complaint, StatusEvent
        from apps.core import clock

        user, target = staff_or_404(staff_code), staff_or_404(str(request.data.get("to", "")))
        if user is None or target is None:
            return Response({"detail": "Both staff accounts must exist."}, status=404)
        if target.role != User.Role.FIELD or not target.is_active or target.department_id != user.department_id:
            return Response({"detail": "Choose an active field worker of the same department."}, status=400)
        jobs = list(Complaint.objects.filter(assigned_to=user, status__in=Complaint.OPEN_STATUSES))
        now = clock.now()
        for c in jobs:
            c.assigned_to = target
            c.save(update_fields=["assigned_to", "updated_at"])
            StatusEvent.objects.create(complaint=c, status=c.status, at=now, by=request.user,
                                       by_name=request.user.full_name,
                                       note=f"Reassigned from {user.full_name} to {target.full_name}")
        record(request, "Jobs reassigned", "User", user.staff_code,
               f"{len(jobs)} open jobs from {user.full_name} to {target.full_name}")
        return Response({"moved": [c.code for c in jobs], "to": staff_dict(target)})


@extend_schema(tags=["admin"])
class AccessReview(APIView):
    """Auth plan A6: the monthly access review (XLSX) for department heads to sign."""

    permission_classes = [IsAdmin]

    @extend_schema(summary="Download the staff access review (XLSX)", responses=OpenApiTypes.BINARY)
    def get(self, request):
        from django.http import HttpResponse
        from django.utils import timezone

        from .lifecycle import access_review_xlsx

        require_recent_sign_in(request)  # a list of every staff account, email and access
        record(request, "Access review downloaded", "User", "-", "Monthly access review")
        resp = HttpResponse(access_review_xlsx(),
                            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        name = f"civicpulse-access-review-{timezone.localdate():%Y-%m}.xlsx"
        resp["Content-Disposition"] = f'attachment; filename="{name}"'
        return resp
