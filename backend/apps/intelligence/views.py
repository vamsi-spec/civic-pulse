from django.db.models import Q
from drf_spectacular.utils import OpenApiTypes, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import IsAdmin, IsStaff, role_required
from apps.accounts.scope import allowed, officer_wards
from apps.complaints.services import WorkflowError
from apps.complaints.views import WorkflowAPIError
from apps.core import clock
from apps.core.audit import record

from . import jobs
from .models import Alert, DuplicateCandidate, HotspotRun, RecurrenceLink
from .representation import alert_dict, duplicate_dict, hotspots_payload, recurrence_dict

R = User.Role
HANDLERS = role_required(R.OFFICER, R.REVIEWER, R.COMMISSIONER)


def run_or_error(fn, **kwargs):
    try:
        return fn(**kwargs)
    except WorkflowError as exc:
        raise WorkflowAPIError(exc.message, exc.status) from exc


@extend_schema(tags=["intelligence"])
class AlertList(APIView):
    permission_classes = [IsStaff]

    @extend_schema(summary="Alerts (?type=Safety|Overdue|Cluster, ?status=, ?open=true)", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        qs = Alert.objects.select_related("complaint__ward", "ward", "handled_by").order_by("-created_at")
        wards = officer_wards(request.user)
        if wards is not None:
            qs = qs.filter(Q(complaint__ward_id__in=wards) | Q(complaint__isnull=True, ward_id__in=wards))
        p = request.query_params
        if p.get("type"):
            qs = qs.filter(type=p["type"])
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("open") == "true":
            qs = qs.exclude(status=Alert.Status.RESOLVED)
        now = clock.now()
        return Response([alert_dict(a, now) for a in qs])


@extend_schema(tags=["intelligence"])
class AlertAction(APIView):
    permission_classes = [HANDLERS]

    @extend_schema(summary="Acknowledge, escalate or resolve an alert",
                   request=inline_serializer("AlertAction", {"status": serializers.CharField()}),
                   responses=OpenApiTypes.OBJECT)
    def post(self, request, code):
        alert = Alert.objects.select_related("complaint__ward", "ward").filter(code__iexact=code).first()
        if alert and not allowed(request.user, alert.complaint.ward_id if alert.complaint_id else alert.ward_id):
            alert = None  # outside the officer's wards: answer as if it did not exist
        if alert is None:
            return Response({"detail": f"Alert {code} not found."}, status=404)
        run_or_error(jobs.alert_action, request=request, alert=alert, status=str(request.data.get("status", "")))
        alert.refresh_from_db()
        return Response(alert_dict(alert, clock.now()))


@extend_schema(tags=["intelligence"])
class DuplicateList(APIView):
    permission_classes = [IsStaff]

    @extend_schema(summary="Possible duplicate pairs, highest score first (?status=Pending)",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        qs = DuplicateCandidate.objects.select_related("complaint_a__ward", "complaint_b", "reviewed_by")
        wards = officer_wards(request.user)
        if wards is not None:
            qs = qs.filter(complaint_a__ward_id__in=wards)
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response([duplicate_dict(d) for d in qs.order_by("-score")])


@extend_schema(tags=["intelligence"])
class DuplicateReview(APIView):
    permission_classes = [role_required(R.OFFICER, R.REVIEWER)]

    @extend_schema(summary="Confirm (merge into one issue) or reject a duplicate pair",
                   request=inline_serializer("DuplicateReview", {"decision": serializers.CharField()}),
                   responses=OpenApiTypes.OBJECT)
    def post(self, request, code):
        cand = DuplicateCandidate.objects.select_related("complaint_a", "complaint_b").filter(code__iexact=code).first()
        if cand and not allowed(request.user, cand.complaint_a.ward_id):
            cand = None
        if cand is None:
            return Response({"detail": f"Pair {code} not found."}, status=404)
        decision = str(request.data.get("decision") or request.data.get("status") or "")
        run_or_error(jobs.review_duplicate, request=request, candidate=cand, decision=decision)
        cand = DuplicateCandidate.objects.select_related("complaint_a__ward", "complaint_b", "reviewed_by").get(
            pk=cand.pk)
        return Response(duplicate_dict(cand))


@extend_schema(tags=["intelligence"])
class HotspotView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(summary="Current hotspot run: clusters, grid baseline and evaluation metrics",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(hotspots_payload(HotspotRun.objects.filter(is_current=True).order_by("-created_at").first()))


@extend_schema(tags=["intelligence"])
class ModelMetrics(APIView):
    """How well the algorithms do against the synthetic ground truth (for the report and the guide)."""

    permission_classes = [IsStaff]

    @extend_schema(summary="Evaluation: hotspot recovery and duplicate precision/recall",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        run = HotspotRun.objects.filter(is_current=True).order_by("-created_at").first()
        return Response({"hotspots": run.metrics if run else None, "hotspotMethod": run.method if run else None,
                         "duplicates": jobs.evaluate_duplicates(), "recurrence": jobs.evaluate_recurrence()})


@extend_schema(tags=["intelligence"])
class RecurrenceList(APIView):
    permission_classes = [IsStaff]

    @extend_schema(summary="Repeat complaints: reported again after the earlier one was closed",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        rows, wards = jobs.recurrence_rows(), officer_wards(request.user)
        return Response(rows if wards is None else [r for r in rows if r.get("ward") in wards])


@extend_schema(tags=["intelligence"])
class RecurrenceReview(APIView):
    permission_classes = [role_required(R.OFFICER, R.REVIEWER)]

    @extend_schema(summary="Confirm a repeat (repair failed) or mark it Not related",
                   request=inline_serializer("RecurrenceReview", {"decision": serializers.CharField()}),
                   responses=OpenApiTypes.OBJECT)
    def post(self, request, code):
        link = RecurrenceLink.objects.select_related("earlier", "later__ward").filter(code__iexact=code).first()
        if link and not allowed(request.user, link.later.ward_id):
            link = None
        if link is None:
            return Response({"detail": f"Repeat link {code} not found."}, status=404)
        decision = str(request.data.get("decision") or request.data.get("reviewStatus") or "")
        run_or_error(jobs.review_recurrence, request=request, link=link, decision=decision)
        link.refresh_from_db()
        return Response(recurrence_dict(link))


JOBS = {
    "overdue": lambda: jobs.scan_overdue(),
    "priority": lambda: {"changed": jobs.recompute_priorities()},
    "hotspots": lambda: hotspots_payload(jobs.run_hotspots())["metrics"],
    "forecasts": lambda: forecast_summary(),
    "ml": lambda: ml_summary(),
}


def ml_summary():
    from apps.forecasting import ml

    clf, risk = ml.train_classifier(), ml.train_sla_risk()
    return {"classifier": clf.metrics["models"][-1]["external"],
            "slaRisk": next(m for m in risk.metrics["models"] if m.get("selected"))}


def forecast_summary():
    from apps.forecasting.jobs import run_forecasts

    run = run_forecasts()
    if run is None:
        return "skipped: not enough weeks of complaints yet"
    return {"models": run.payload["modelByHorizon"], "seconds": run.duration_s}


@extend_schema(tags=["intelligence"])
class RunJob(APIView):
    """Run a background job now instead of waiting for the worker (handy during a demo)."""

    permission_classes = [IsAdmin]

    @extend_schema(summary="Run a job now: overdue, priority, hotspots, forecasts or ml", request=None,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request, name):
        if name not in JOBS:
            return Response({"detail": f"Unknown job. Choose one of: {', '.join(JOBS)}."}, status=400)
        result = JOBS[name]()
        record(request, "Job run", "Job", name, str(result)[:250])
        return Response({"job": name, "result": result})
