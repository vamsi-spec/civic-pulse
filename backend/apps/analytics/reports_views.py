from datetime import date, timedelta

from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics_engine.sla_report import to_pdf, to_xlsx
from apps.accounts.models import User
from apps.accounts.permissions import role_required
from apps.accounts.scope import officer_wards
from apps.core import clock
from apps.core.audit import record

from .reports import day_start, month_range, report_for

R = User.Role
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@extend_schema(tags=["reports"])
class SlaReportView(APIView):
    """SLA performance for a period, as JSON, Excel or PDF. Reviewers see their own department."""

    permission_classes = [role_required(R.COMMISSIONER, R.ADMIN, R.OFFICER, R.REVIEWER)]

    @extend_schema(
        summary="SLA report (?month=2026-11 or ?from=&to=, ?department=, ?download=xlsx|pdf)",
        parameters=[OpenApiParameter(n, str, required=False) for n in ("month", "from", "to", "department",
                                                                        "download")],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request):
        q = request.query_params
        try:
            if q.get("month"):
                start, end = month_range(q["month"])
            else:
                today = clock.now().date()
                first = date.fromisoformat(q["from"]) if q.get("from") else today.replace(day=1)
                last = date.fromisoformat(q["to"]) if q.get("to") else today
                if last < first or (last - first).days > 400:
                    return Response({"detail": "Pick a period of up to about a year, ending after it starts."}, 400)
                start, end = day_start(first), day_start(last + timedelta(days=1))
        except (ValueError, TypeError):
            return Response({"detail": "Dates must look like 2026-11-30 and months like 2026-11."}, status=400)
        department = q.get("department") or None
        if request.user.role == R.REVIEWER and request.user.department_id:
            department = request.user.department_id
        label = f"{start:%d %b %Y} – {(end - timedelta(days=1)):%d %b %Y}"
        report = report_for(start, end, department=department, wards=officer_wards(request.user),
                            title=f"SLA performance, {label}" + (f" ({department})" if department else ""))
        kind = q.get("download")
        if kind not in ("xlsx", "pdf"):
            return Response(report)
        record(request, "Report downloaded", "Report", f"{start:%Y-%m-%d}", f"{kind.upper()}: {report['title']}")
        body, mime = (to_xlsx(report), XLSX) if kind == "xlsx" else (to_pdf(report), "application/pdf")
        resp = HttpResponse(body, content_type=mime)
        resp["Content-Disposition"] = f'attachment; filename="civicpulse-sla-{start:%Y%m%d}-{end:%Y%m%d}.{kind}"'
        return resp
