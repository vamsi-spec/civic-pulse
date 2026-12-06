from drf_spectacular.utils import OpenApiTypes, extend_schema, inline_serializer
from rest_framework import parsers, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import IsStaff, role_required

from . import evidence as service
from .models import Complaint, Evidence
from .representation import evidence_dict
from .services import WorkflowError
from .views import WorkflowAPIError

R = User.Role


class UploadSerializer(serializers.Serializer):
    complaint = serializers.CharField(help_text="Complaint ID, e.g. CP-AP-01448")
    before_photo = serializers.FileField()
    after_photo = serializers.FileField()
    before_at = serializers.DateTimeField(required=False, help_text="When the browser took the photo (fallback)")
    after_at = serializers.DateTimeField(required=False)
    gps_lat = serializers.FloatField(required=False, min_value=-90, max_value=90)
    gps_lng = serializers.FloatField(required=False, min_value=-180, max_value=180)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=1000)


def evidence_queryset(user):
    """Field staff see their own uploads; reviewers see their department; other staff see everything."""
    qs = Evidence.objects.select_related("complaint__ward").order_by("-after_at", "-id")
    if user.role == R.FIELD:
        return qs.filter(staff=user)
    if user.role == R.REVIEWER and user.department_id:
        return qs.filter(complaint__department_id=user.department_id)
    return qs


@extend_schema(tags=["field work"])
class EvidenceView(APIView):
    parser_classes = [parsers.MultiPartParser, parsers.FormParser]

    def get_permissions(self):
        if self.request.method == "POST":
            return [role_required(R.FIELD)()]
        return [IsStaff()]

    @extend_schema(summary="Repair evidence (?status=Pending Review). Reviewers see their own department only.",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        qs = evidence_queryset(request.user)
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response([evidence_dict(e, request) for e in qs])

    @extend_schema(summary="Upload before/after photos for an assigned job; the job moves to Resolved",
                   request=UploadSerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        body = UploadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        complaint = Complaint.objects.filter(code__iexact=data.pop("complaint").strip()).first()
        if complaint is None:
            return Response({"detail": "Complaint not found."}, status=404)
        try:
            ev = service.upload(request=request, complaint=complaint, before=data.pop("before_photo"),
                                after=data.pop("after_photo"), **data)
        except WorkflowError as exc:
            raise WorkflowAPIError(exc.message, exc.status) from exc
        return Response(evidence_dict(Evidence.objects.select_related("complaint__ward").get(pk=ev.pk), request),
                        status=201)


@extend_schema(tags=["field work"])
class EvidenceDecision(APIView):
    permission_classes = [role_required(R.REVIEWER)]

    @extend_schema(summary="Reviewer decision: Approved (closes), Reopened, or More Evidence Requested",
                   request=inline_serializer("EvidenceDecision", {"decision": serializers.CharField(),
                                                                  "comment": serializers.CharField(required=False)}),
                   responses=OpenApiTypes.OBJECT)
    def post(self, request, code):
        ev = Evidence.objects.select_related("complaint__ward").filter(code__iexact=code).first()
        if ev is None:
            return Response({"detail": f"Evidence {code} not found."}, status=404)
        decision = str(request.data.get("decision") or request.data.get("status") or "")
        try:
            service.decide(request=request, evidence=ev, decision=decision,
                           comment=str(request.data.get("comment", "")).strip())
        except WorkflowError as exc:
            raise WorkflowAPIError(exc.message, exc.status) from exc
        ev.refresh_from_db()
        return Response(evidence_dict(ev, request))
