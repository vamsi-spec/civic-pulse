from apps.accounts.permissions import IsAdmin, ReadOnlyOrAdmin
from django.conf import settings
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import filters as drf_filters
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import clock
from .audit import record
from .models import AuditLog, Category, Department, SystemConfig
from .modes import is_production
from .serializers import AuditLogSerializer, CategorySerializer, DepartmentSerializer


@extend_schema(tags=["reference"], summary="Complaint categories with severity and SLA")
class CategoryList(generics.ListAPIView):
    queryset = Category.objects.filter(is_active=True).order_by("department__name", "name")
    serializer_class = CategorySerializer
    pagination_class = None
    filter_backends = []

    def get_permissions(self):
        return [IsAdmin()] if self.request.method == "PUT" else [AllowAny()]

    @extend_schema(summary="Update categories (admin): name, severity (0–1), slaHours, safety, color",
                   request=OpenApiTypes.OBJECT, responses=CategorySerializer(many=True))
    def put(self, request):
        from apps.accounts.stepup import require_recent_sign_in

        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        rows = request.data if isinstance(request.data, list) else request.data.get("categories", [])
        cats = {c.code: c for c in Category.objects.all()}
        errors, changes, rescore = [], [], False
        for r in rows:
            c = cats.get(r.get("id"))
            if c is None:
                errors.append(f"Unknown category {r.get('id')!r}")
                continue
            try:
                severity = float(r.get("severity", c.severity))
                sla = int(r.get("slaHours", c.sla_hours))
            except (TypeError, ValueError):
                errors.append(f"{c.code}: severity and slaHours must be numbers")
                continue
            if not (0 <= severity <= 1) or not (1 <= sla <= 24 * 60):
                errors.append(f"{c.code}: severity must be 0–1 and slaHours 1–1440")
                continue
            new = {"name": str(r.get("name", c.name))[:80], "severity": severity, "sla_hours": sla,
                   "is_safety": bool(r.get("safety", c.is_safety)), "color": str(r.get("color", c.color))[:7]}
            diff = [f"{k} {getattr(c, k)}→{v}" for k, v in new.items() if getattr(c, k) != v]
            if diff:
                rescore = rescore or any(k in ("severity", "is_safety") for k in new if getattr(c, k) != new[k])
                for k, v in new.items():
                    setattr(c, k, v)
                c.save()
                changes.append(f"{c.name}: {', '.join(diff)}")
        if errors:
            return Response({"detail": "; ".join(errors)}, status=400)
        if changes:
            record(request, "Categories changed", "Category", "-", " | ".join(changes)[:2000])
        if rescore:
            from apps.intelligence.jobs import recompute_priorities  # severity feeds every priority score

            recompute_priorities()
        return Response(CategorySerializer(self.get_queryset(), many=True).data)


@extend_schema(tags=["reference"], summary="Municipal departments")
class DepartmentList(generics.ListAPIView):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    permission_classes = [AllowAny]
    pagination_class = None
    filter_backends = []


@extend_schema(tags=["reference"])
def check_workflow_config(data):
    """Validate the P3 deadline calendar and escalation settings; returns a message or None."""
    from datetime import date

    cal = data.get("slaCalendar")
    if cal is not None:
        days = cal.get("workdays") if isinstance(cal, dict) else None
        if not isinstance(days, list) or not days or any(not isinstance(d, int) or not 0 <= d <= 6 for d in days):
            return "slaCalendar.workdays must list at least one day number from 0 (Monday) to 6 (Sunday)."
        try:
            [date.fromisoformat(str(h)) for h in cal.get("holidays", [])]
        except ValueError:
            return "slaCalendar.holidays must be dates like 2026-10-02."
    esc = data.get("escalation")
    if esc is not None:
        try:
            l2, l3 = float(esc.get("level2AfterHours", 24)), float(esc.get("level3AfterHours", 72))
        except (TypeError, ValueError, AttributeError):
            return "escalation hours must be numbers."
        if not 0 < l2 < l3:
            return "Level 3 must come after level 2, and both after the deadline (hours greater than 0)."
    return None


class ConfigView(APIView):
    """Priority weights and algorithm thresholds. Everyone signed in can read; admins can change."""

    permission_classes = [ReadOnlyOrAdmin]

    @extend_schema(summary="Current configuration", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(SystemConfig.current())

    @extend_schema(summary="Replace configuration (admin)", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def put(self, request):
        from apps.accounts.stepup import require_recent_sign_in

        require_recent_sign_in(request)  # auth plan A5: confirm identity first
        if not isinstance(request.data, dict):
            return Response({"detail": "Send a JSON object."}, status=400)
        problem = check_workflow_config(request.data)
        if problem:
            return Response({"detail": problem}, status=400)
        cfg, _ = SystemConfig.objects.get_or_create(key="default")
        before = cfg.data
        cfg.data = {**before, **request.data}
        cfg.updated_by = request.user
        cfg.save()
        changed = sorted(k for k in request.data if before.get(k) != request.data[k])
        record(request, "Configuration changed", "Config", "default", "Changed: " + (", ".join(changed) or "nothing"))
        if "weights" in changed:
            from apps.intelligence.jobs import recompute_priorities  # core must not import intelligence at load time

            recompute_priorities()
        return Response(cfg.data)


@extend_schema(tags=["admin"])
class DemoReset(APIView):
    """Wipe and reload the demo data (admin). Takes about half a minute."""

    permission_classes = [IsAdmin]

    @extend_schema(summary="Reset the demo data to the original seed (admin)", request=None,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        import io

        from django.core.management import call_command

        from .modes import DEMO_ONLY, is_production

        if is_production():
            return Response({"detail": DEMO_ONLY}, status=403)
        out = io.StringIO()
        call_command("seed_demo", reset=True, stdout=out)
        return Response({"detail": "Demo data reloaded. Everyone needs to sign in again.",
                         "log": out.getvalue().splitlines()[-12:]})


@extend_schema(tags=["reference"], summary="Dataset facts and live record counts", responses=OpenApiTypes.OBJECT)
class MetaView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        from apps.geo.models import Ward
        from apps.intelligence.models import Alert, DuplicateCandidate, Hotspot, RecurrenceLink

        from apps.accounts.models import User
        from apps.complaints.models import Complaint, Evidence

        stored = SystemConfig.objects.filter(key="dataset_meta").values_list("data", flat=True).first() or {}
        counts = {
            "complaints": Complaint.objects.count(),
            "wards": Ward.objects.count(),
            "users": User.objects.exclude(role=User.Role.CITIZEN).count(),
            "hotspots": Hotspot.objects.filter(run__is_current=True).count(),
            "duplicates": DuplicateCandidate.objects.count(),
            "recurrences": RecurrenceLink.objects.count(),
            "alerts": Alert.objects.count(),
            "evidence": Evidence.objects.count(),
        }
        return Response(
            {
                "city": "Visakhapatnam (GVMC)",
                "synthetic": Complaint.objects.filter(is_synthetic=True).exists() or not is_production(),
                "referenceDate": settings.DEMO_REFERENCE_DATE,
                **stored,
                "appMode": settings.APP_MODE,
                "demoClock": bool(settings.DEMO_CLOCK),
                "serverNow": clock.now().isoformat().replace("+00:00", "Z"),
                "counts": counts,
                "source": "database",
            }
        )


# ---------------------------------------------------------------- audit log


@extend_schema(tags=["admin"], summary="Audit log (admin only). Filters: ?action=&role=&entity_id=&search=")
class AuditLogList(generics.ListAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdmin]
    filter_backends = [drf_filters.SearchFilter]
    search_fields = ["actor_name", "entity_id", "details", "action"]

    def get_queryset(self):
        qs = AuditLog.objects.all()
        p = self.request.query_params
        for param, field in (("action", "action"), ("role", "role"), ("entity_id", "entity_id")):
            if p.get(param):
                qs = qs.filter(**{field: p[param]})
        return qs.order_by("-at", "-id")
