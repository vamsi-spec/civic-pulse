"""
Public city summary for the home page (no sign-in): complaints per ward in the last 90 days and current hotspot
areas. Only counts and areas, never individual complaints or personal data. Cached for 10 minutes.
"""

from datetime import timedelta

from django.core.cache import cache
from django.db.models import Count
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.complaints.models import Complaint
from apps.complaints.representation import iso
from apps.core import clock
from apps.intelligence.models import Hotspot

DAYS = 90
CACHE_KEY, CACHE_S = "public-summary", 600


def build():
    now = clock.now()
    rows = (Complaint.objects.filter(created_at__gte=now - timedelta(days=DAYS)).exclude(status="Merged")
            .values("ward_id").annotate(n=Count("id")).order_by("ward_id"))
    hotspots = Hotspot.objects.filter(run__is_current=True, run__is_ground_truth=False).order_by("-count")
    return {
        "generatedAt": iso(now), "days": DAYS,
        "wards": [{"ward": r["ward_id"], "count": r["n"]} for r in rows],
        "total": sum(r["n"] for r in rows),
        "hotspots": [{"id": h.code, "center": [round(h.center_lat, 4), round(h.center_lng, 4)],
                      "radiusM": round(h.radius_m), "count": h.count, "openCount": h.open_count,
                      "overdueCount": h.overdue_count, "category": h.dominant_category_id} for h in hotspots],
        "synthetic": Complaint.objects.filter(is_synthetic=True).exists(),
    }


@extend_schema(tags=["public"])
class PublicSummary(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle]

    @extend_schema(summary="City summary for the public home page (counts per ward, hotspot areas)",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        data = cache.get(CACHE_KEY)
        if data is None:
            data = build()
            cache.set(CACHE_KEY, data, CACHE_S)
        return Response(data)
