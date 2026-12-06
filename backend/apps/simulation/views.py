import time

from drf_spectacular.utils import OpenApiTypes, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics_engine import simulator
from apps.accounts.models import User
from apps.accounts.permissions import role_required
from apps.complaints.models import Complaint
from apps.complaints.representation import iso
from apps.core import clock
from apps.core.models import Category

R = User.Role


class Params(serializers.Serializer):
    crews = serializers.IntegerField(min_value=1, max_value=50, default=3)
    hoursPerDay = serializers.FloatField(min_value=1, max_value=12, default=7)
    days = serializers.IntegerField(min_value=1, max_value=60, default=30)
    demand = serializers.FloatField(min_value=0.25, max_value=3, default=1)
    seeds = serializers.IntegerField(min_value=1, max_value=5, default=3)


def simulation_inputs():
    """The open backlog and full history in the shape the simulator expects (newest first, like the screens)."""
    history = [
        {"id": c.code, "category": c.category_id, "createdAt": iso(c.created_at), "status": c.status,
         "isOpen": c.is_open, "priorityComponents": c.priority_components}
        for c in Complaint.objects.only("code", "category", "created_at", "status", "priority_components")
        .order_by("-created_at")
    ]
    categories = [{"id": c.code, "severity": c.severity, "slaHours": c.sla_hours, "safety": c.is_safety}
                  for c in Category.objects.all()]
    return [h for h in history if h["isOpen"]], history, categories


@extend_schema(tags=["planning"])
class RunSimulation(APIView):
    permission_classes = [role_required(R.OFFICER, R.COMMISSIONER)]

    @extend_schema(summary="Compare crew allocation policies on the current backlog (simulated)",
                   request=Params, responses=inline_serializer("SimulationResult", {
                       "rows": serializers.ListField(), "solver": serializers.CharField()}))
    def post(self, request):
        body = Params(data=request.data)
        body.is_valid(raise_exception=True)
        params = body.validated_data
        backlog, history, categories = simulation_inputs()
        started = time.monotonic()
        solver = "ilp" if simulator.ilp_available() else "dp"
        rows = simulator.run_simulation(backlog, history, categories, clock.now().isoformat(), params, solver)
        return Response({
            "params": params, "rows": rows, "referenceDate": clock.now().isoformat(),
            "solver": "Integer linear programme (PuLP + CBC)" if solver == "ilp" else "Exact dynamic programming",
            "backlog": len(backlog), "seconds": round(time.monotonic() - started, 2),
        })


@extend_schema(tags=["planning"])
class SimulationPolicies(APIView):
    permission_classes = [role_required(R.OFFICER, R.COMMISSIONER)]

    @extend_schema(summary="The policies the simulator compares and the repair hours it assumes",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response({"policies": simulator.POLICIES, "repairHours": simulator.REPAIR_HOURS})
