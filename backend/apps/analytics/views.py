"""
Dashboard numbers computed in the database. Each endpoint takes the same filters as /api/complaints/
and returns the same shape as the demo's analyticsService, so the charts work unchanged.
"""

from collections import defaultdict
from datetime import UTC
from math import floor
from statistics import median

from django.core.cache import cache
from django.db.models import Count, Max, Q
from django.db.models.functions import TruncMonth
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics_engine.actions import recommend
from analytics_engine.equity import ward_table
from analytics_engine.relationships import rules as relationship_rules
from apps.accounts.permissions import IsStaff
from apps.complaints.filters import ComplaintFilter
from apps.complaints.models import Complaint
from apps.core import clock
from apps.core.datacache import cached_get
from apps.core.models import Category, Department
from apps.forecasting.jobs import current_forecasts
from apps.geo.models import Ward
from apps.intelligence.jobs import recurrence_rows
from apps.intelligence.models import Alert, HotspotRun, RecurrenceLink
from apps.intelligence.representation import alert_dict, hotspots_payload

S = Complaint.Status
OPEN = Q(status__in=Complaint.OPEN_STATUSES)
NOT_MERGED = ~Q(status=S.MERGED)


def js_round(x):
    """Round half up, like JavaScript's Math.round (Python's round() rounds halves to even)."""
    return floor(x + 0.5)


def pct(a, b):
    return floor(a / b * 1000 + 0.5) / 10 if b else 0


def med(values):
    values = [v for v in values if v is not None]
    return js_round(median(values)) if values else 0


class AnalyticsView(APIView):
    permission_classes = [IsStaff]
    drop = ()  # filters this endpoint ignores (e.g. by-ward ignores ?ward=)
    cache_s = 300  # answers are cached until a complaint changes (phase P6), at most this long

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if "get" in cls.__dict__ and cls.cache_s:
            cls.get = cached_get(cls.__name__, cls.cache_s)(cls.get)

    def complaints(self, request):
        params = request.query_params.copy()
        for key in self.drop:
            params.pop(key, None)
        return ComplaintFilter(params, queryset=Complaint.objects.all(), request=request).qs


@extend_schema(tags=["analytics"], summary="Headline numbers", responses=OpenApiTypes.OBJECT)
class Kpis(AnalyticsView):
    def get(self, request):
        qs = self.complaints(request)
        real = qs.filter(NOT_MERGED)
        agg = real.aggregate(
            n=Count("id"), open=Count("id", filter=OPEN),
            resolved=Count("id", filter=Q(status__in=[S.RESOLVED, S.CLOSED])),
            overdue=Count("id", filter=Q(is_overdue=True)),
            overdue_open=Count("id", filter=OPEN & Q(is_overdue=True)),
            safety_open=Count("id", filter=OPEN & Q(is_safety=True)),
        )
        hours = real.filter(status__in=[S.RESOLVED, S.CLOSED]).values_list("resolution_hours", flat=True)
        forecasts = current_forecasts()
        return Response({
            "total": qs.count(), "open": agg["open"], "resolved": agg["resolved"],
            "overdueOpen": agg["overdue_open"], "overduePct": pct(agg["overdue"], agg["n"]),
            "safetyOpen": agg["safety_open"],
            "relatedGroups": qs.exclude(group=None).values("group").distinct().count(),
            "highRiskWards": sum(1 for w in forecasts["wards"] if w.get("risk7") == "High"),
            "medianResolutionHours": med(hours),
        })


@extend_schema(tags=["analytics"], summary="Complaints received, resolved and overdue per month",
               responses=OpenApiTypes.OBJECT)
class Trend(AnalyticsView):
    drop = ("days", "from", "to")

    def get(self, request):
        rows = (self.complaints(request).annotate(m=TruncMonth("created_at", tzinfo=UTC)).values("m")
                .annotate(received=Count("id"), resolved=Count("id", filter=Q(resolved_at__isnull=False)),
                          overdue=Count("id", filter=Q(is_overdue=True)))
                .order_by("m"))
        return Response([{"month": r["m"].strftime("%Y-%m"), "received": r["received"], "resolved": r["resolved"],
                          "overdue": r["overdue"]} for r in rows])


@extend_schema(tags=["analytics"], summary="Counts per category", responses=OpenApiTypes.OBJECT)
class ByCategory(AnalyticsView):
    def get(self, request):
        counts = {r["category_id"]: r for r in self.complaints(request).values("category_id")
                  .annotate(count=Count("id"), open=Count("id", filter=OPEN))}
        out = [{"id": c.code, "name": c.name, "color": c.color, "count": counts.get(c.code, {}).get("count", 0),
                "open": counts.get(c.code, {}).get("open", 0)} for c in Category.objects.filter(is_active=True)]
        return Response(sorted(out, key=lambda r: -r["count"]))


def grouped(qs, key):
    """Per-group count, open, overdue and median resolution time (merged reports excluded)."""
    stats = {r[key]: r for r in qs.filter(NOT_MERGED).values(key).annotate(
        count=Count("id"), open=Count("id", filter=OPEN), overdue=Count("id", filter=Q(is_overdue=True)),
        overdue_open=Count("id", filter=OPEN & Q(is_overdue=True)))}
    hours = defaultdict(list)
    for k, h in qs.filter(NOT_MERGED, resolution_hours__isnull=False).values_list(key, "resolution_hours"):
        hours[k].append(h)
    return stats, hours


@extend_schema(tags=["analytics"], summary="Counts and service levels per ward", responses=OpenApiTypes.OBJECT)
class ByWard(AnalyticsView):
    drop = ("ward",)

    def get(self, request):
        stats, hours = grouped(self.complaints(request), "ward_id")
        out = []
        for w in Ward.objects.all():
            s = stats.get(w.number, {})
            out.append({"ward": w.number, "name": w.name, "population": w.population, "count": s.get("count", 0),
                        "open": s.get("open", 0), "overduePct": pct(s.get("overdue", 0), s.get("count", 0)),
                        "medianResolutionHours": med(hours[w.number])})
        return Response(out)


@extend_schema(tags=["analytics"], summary="Counts and service levels per department", responses=OpenApiTypes.OBJECT)
class ByDepartment(AnalyticsView):
    def get(self, request):
        stats, hours = grouped(self.complaints(request), "department_id")
        out = []
        for d in Department.objects.all():
            s = stats.get(d.code, {})
            out.append({"id": d.code, "name": d.name, "head": d.head_name, "count": s.get("count", 0),
                        "open": s.get("open", 0), "overdueOpen": s.get("overdue_open", 0),
                        "overduePct": pct(s.get("overdue", 0), s.get("count", 0)),
                        "medianResolutionHours": med(hours[d.code])})
        return Response(out)


@extend_schema(tags=["analytics"], summary="Recommended actions (?ward=)", responses=OpenApiTypes.OBJECT)
class RecommendedActions(AnalyticsView):
    def get(self, request):
        now = clock.now()
        run = HotspotRun.objects.filter(is_current=True).order_by("-created_at").first()
        alerts = [alert_dict(a, now) for a in
                  Alert.objects.select_related("complaint__ward", "ward").order_by("-created_at")]
        return Response(recommend(current_forecasts()["wards"], hotspots_payload(run)["hotspots"], alerts,
                                  recurrence_rows(), ward=request.query_params.get("ward")))


# ------------------------------------------------------------------ relationships and fairness (B7)
def _cache_key(name):
    """Changes whenever a complaint changes, so cached results never go stale."""
    agg = Complaint.objects.aggregate(n=Count("id"), last=Max("updated_at"))
    return f"{name}:{agg['n']}:{agg['last']}"


@extend_schema(tags=["analytics"], summary="Association rules between issue types (with typical delay in weeks)",
               responses=OpenApiTypes.OBJECT)
class Relationships(AnalyticsView):
    def get(self, request):
        key = _cache_key("relationships")
        data = cache.get(key)
        if data is None:
            cats = list(Category.objects.order_by("code"))
            items = [{"ward": w, "category": c, "created_at": t} for w, c, t in
                     Complaint.objects.filter(NOT_MERGED).values_list("ward_id", "category_id", "created_at")]
            data = relationship_rules(items, [c.code for c in cats])
            info = {c.code: c for c in cats}
            data["nodes"] = [{**n, "name": info[n["id"]].name, "color": info[n["id"]].color} for n in data["nodes"]]
            cache.set(key, data, 600)
        return Response(data)


@extend_schema(tags=["analytics"], summary="Service fairness per ward: rates, Gini and possible blind spots",
               responses=OpenApiTypes.OBJECT)
class Equity(AnalyticsView):
    def get(self, request):
        wards = [{"number": w.number, "name": w.name, "population": w.population, "density": w.density,
                  "drainage_pct": w.drainage_coverage_pct, "road_density": w.road_density_km_per_km2,
                  "source": w.indicator_source, "source_date": w.indicator_date,
                  "missingness": w.indicator_missingness} for w in Ward.objects.all()]
        complaints = [{"ward": w, "resolution_hours": h, "is_overdue": o} for w, h, o in
                      Complaint.objects.filter(duplicate_of__isnull=True)
                      .values_list("ward_id", "resolution_hours", "is_overdue")]
        rec = dict(RecurrenceLink.objects.values("later__ward").annotate(n=Count("id"))
                   .values_list("later__ward", "n"))
        return Response(ward_table(wards, complaints, rec))
