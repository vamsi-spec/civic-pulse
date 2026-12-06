from drf_spectacular.utils import OpenApiTypes, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsStaff
from apps.complaints.models import Complaint

from . import ml
from .models import ModelVersion


@extend_schema(tags=["ml"])
class Classify(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "classify"

    @extend_schema(summary="Suggest a category from a complaint description",
                   request=inline_serializer("ClassifyText", {"text": serializers.CharField()}),
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        text = str(request.data.get("text", "")).strip()
        if len(text) < 5:
            return Response({"detail": "Write a few words about the problem first."}, status=400)
        return Response(ml.classify(text[:1000]))


@extend_schema(tags=["ml"])
class SlaRisk(APIView):
    permission_classes = [IsStaff]

    @extend_schema(summary="Chance that this complaint misses its deadline, with the main reasons",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request, code):
        c = Complaint.objects.filter(code__iexact=code).first()
        if c is None:
            return Response({"detail": f"Complaint {code} not found."}, status=404)
        result = ml.sla_risk_for(c)
        if result is None:
            return Response({"detail": "The deadline-risk model has not been trained yet "
                                       "(python manage.py run_job ml)."}, status=503)
        return Response(result)


@extend_schema(tags=["ml"])
class Evaluation(APIView):
    permission_classes = [IsStaff]

    @extend_schema(summary="Evaluation of the classifier and the deadline-risk model", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        out = {}
        for kind in (ModelVersion.Kind.CLASSIFIER, ModelVersion.Kind.SLA_RISK):
            v = ModelVersion.objects.filter(kind=kind, is_active=True).order_by("-created_at").first()
            out[kind] = None if v is None else {"algorithm": v.algorithm, "trainedAt": v.created_at.isoformat(),
                                                **v.metrics}
        return Response(out)
