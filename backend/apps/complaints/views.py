import csv

from apps.accounts.permissions import role_required
from apps.accounts.scope import officer_wards
from apps.core.models import Category
from apps.intelligence.models import Hotspot
from django.db.models import Avg, Count, F, Prefetch, Q
from django.db.models.functions import Floor
from django.http import StreamingHttpResponse
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiTypes, extend_schema, inline_serializer
from rest_framework import mixins, parsers, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound
from rest_framework.filters import OrderingFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import User

from . import services, workflow
from .filters import ComplaintFilter
from .images import PhotoError, process_photo
from .models import Complaint, StatusEvent
from .representation import complaint_dict

R = User.Role
POINTS_ZOOM = 16  # from this zoom the map shows every complaint as its own marker
POINTS_LIMIT = 400  # …or whenever this few are in view
EXPORT_LIMIT = 100_000


class CreateComplaintSerializer(serializers.Serializer):
    category = serializers.SlugRelatedField(slug_field="code", queryset=Category.objects.filter(is_active=True))
    description = serializers.CharField(min_length=10, max_length=2000)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)
    address = serializers.CharField(max_length=200, required=False, allow_blank=True)
    photo = serializers.FileField(required=False, allow_null=True)
    source = serializers.ChoiceField(choices=Complaint.Source.choices, required=False)
    citizen_name = serializers.CharField(
        max_length=120, required=False, help_text="When staff file a complaint on someone's behalf"
    )
    citizen_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)


StatusBody = inline_serializer(
    "StatusChange", {"status": serializers.CharField(), "note": serializers.CharField(required=False)}
)
AssignBody = inline_serializer(
    "Assign", {"staff": serializers.CharField(help_text="Field worker's name, staff code or id")}
)
EscalateBody = inline_serializer("Escalate", {"reason": serializers.CharField(required=False)})
TransferBody = inline_serializer("Transfer", {"category": serializers.CharField(), "reason": serializers.CharField()})
FeedbackBody = inline_serializer("Feedback", {"rating": serializers.IntegerField(min_value=1, max_value=5),
                                              "feedback": serializers.CharField(required=False)})
ReopenBody = inline_serializer("CitizenReopen", {"reason": serializers.CharField()})
NoteBody = inline_serializer("Note", {"text": serializers.CharField(),
                                      "internal": serializers.BooleanField(required=False, default=True)})


def current_hotspots(ids=None):
    """{complaint_id: hotspot code} for the latest hotspot run."""
    through = Hotspot.members.through.objects.filter(hotspot__run__is_current=True)
    if ids is not None:
        through = through.filter(complaint_id__in=ids)
    return dict(through.values_list("complaint_id", "hotspot__code"))


@extend_schema(tags=["complaints"])
class ComplaintViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                       viewsets.GenericViewSet):
    """Complaints in the same JSON shape as the demo's complaints.json."""

    lookup_field = "code"
    lookup_value_regex = r"[A-Za-z0-9\-]+"
    filterset_class = ComplaintFilter
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    ordering_fields = ["created_at", "due_at", "priority_score", "code", "ward", "status", "category"]
    ordering = ["-created_at"]
    parser_classes = [parsers.JSONParser, parsers.MultiPartParser, parsers.FormParser]

    def get_permissions(self):
        if self.action == "create":
            return [role_required(R.CITIZEN, R.OFFICER)()]
        if self.action == "change_status":
            return [role_required(R.OFFICER, R.FIELD, R.REVIEWER)()]
        if self.action == "assign":
            return [role_required(R.OFFICER)()]
        if self.action == "escalate":
            return [role_required(R.OFFICER, R.REVIEWER, R.COMMISSIONER)()]
        if self.action == "transfer":
            return [role_required(R.OFFICER)()]
        if self.action in ("feedback", "reopen_request"):
            return [role_required(R.CITIZEN)()]
        return [IsAuthenticated()]

    def get_throttles(self):
        self.throttle_scope = "complaint_create" if self.action == "create" else None
        return super().get_throttles()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # API docs generation has no real user
            return Complaint.objects.none()
        qs = Complaint.objects.select_related(
            "category", "ward", "officer", "assigned_to", "group", "duplicate_of", "recurrence_of"
        )
        if self.request.user.role == R.CITIZEN and self.action == "list":
            qs = qs.filter(citizen=self.request.user)  # citizens only list their own complaints
        wards = officer_wards(self.request.user)
        if wards is not None:  # production: a ward officer only works on complaints in their own wards
            qs = qs.filter(ward_id__in=wards)
        if self.wants_history():
            qs = qs.prefetch_related(Prefetch("history", queryset=StatusEvent.objects.order_by("at")))
        return qs

    def wants_history(self):
        return self.action != "list" or self.request.query_params.get("include") == "history"

    def get_object(self):
        code = self.kwargs["code"].strip()
        obj = self.get_queryset().filter(code__iexact=code).first()
        if obj is None:
            raise NotFound(f"Complaint {code} not found.")
        return obj

    def to_json(self, items, history=None):
        history = self.wants_history() if history is None else history
        hot = current_hotspots([c.id for c in items])
        return [complaint_dict(c, user=self.request.user, request=self.request, hotspot=hot.get(c.id),
                               with_history=history) for c in items]

    def respond(self, c, code=200):
        return Response(self.to_json([c], history=True)[0], status=code)

    # ---- read
    @extend_schema(summary="List complaints (filters, ordering, ?page_size=, ?include=history)",
                   responses=OpenApiTypes.OBJECT)
    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(self.to_json(page))

    @extend_schema(summary="One complaint with its timeline", responses=OpenApiTypes.OBJECT)
    def retrieve(self, request, *args, **kwargs):
        return self.respond(self.get_object())

    @extend_schema(summary="Complaints in the same issue group, and repeat complaints",
                   responses=OpenApiTypes.OBJECT)
    @action(detail=True)
    def related(self, request, code=None):
        c = self.get_object()
        base = Complaint.objects.select_related("category", "ward", "officer", "assigned_to", "group",
                                                "duplicate_of", "recurrence_of")
        group = list(base.filter(group_id=c.group_id).exclude(pk=c.pk)) if c.group_id else []
        rec_q = Q(recurrence_of=c)
        if c.recurrence_of_id:
            rec_q |= Q(pk=c.recurrence_of_id)
        recurrence = list(base.filter(rec_q))
        return Response({"group": self.to_json(group, history=False),
                         "recurrence": self.to_json(recurrence, history=False)})

    @extend_schema(summary="My complaints (citizen) or my jobs (field staff)", responses=OpenApiTypes.OBJECT)
    @action(detail=False)
    def mine(self, request):
        qs = Complaint.objects.select_related("category", "ward", "officer", "assigned_to", "group", "duplicate_of",
                                              "recurrence_of").prefetch_related("history")
        mine = Q(citizen=request.user) if request.user.role == R.CITIZEN else Q(assigned_to=request.user)
        return Response(self.to_json(list(qs.filter(mine).order_by("-created_at")), history=True))

    @extend_schema(summary="Map points: every complaint as a compact row (filters apply, no pagination)",
                   responses=OpenApiTypes.OBJECT)
    @action(detail=False)
    def points(self, request):
        """Light enough for 50,000 complaints: only the fields a map marker needs, no personal data."""
        qs = self.filter_queryset(Complaint.objects.all())
        wards = officer_wards(request.user)
        if wards is not None:
            qs = qs.filter(ward_id__in=wards)
        fields = ["code", "lat", "lng", "category_id", "status", "priority", "ward_id", "is_safety"]
        rows = list(qs.order_by().values_list(*fields))
        return Response({"fields": ["id", "lat", "lng", "category", "status", "priority", "ward", "safety"],
                         "count": len(rows), "rows": rows})

    @extend_schema(summary="Map clusters: complaints grouped by area for the current view (?zoom=&bbox=s,w,n,e)",
                   responses=OpenApiTypes.OBJECT)
    @action(detail=False)
    def clusters(self, request):
        """Phase P6: the map asks only for what it shows. Zoomed out, complaints are counted per grid cell in the
        database (a few hundred rows instead of lakhs); zoomed in, or when few are visible, individual points."""
        qs = self.filter_queryset(Complaint.objects.exclude(status=Complaint.Status.MERGED)).order_by()
        wards = officer_wards(request.user)
        if wards is not None:
            qs = qs.filter(ward_id__in=wards)
        try:
            zoom = max(1, min(int(request.query_params.get("zoom", 12)), 20))
            raw = request.query_params.get("bbox")
            bbox = [float(x) for x in raw.split(",")] if raw else None
        except (TypeError, ValueError):
            return Response({"detail": "zoom must be a number and bbox south,west,north,east."}, status=400)
        if bbox and len(bbox) == 4:
            s, w, n, e = bbox
            qs = qs.filter(lat__gte=s, lat__lte=n, lng__gte=w, lng__lte=e)
        total = qs.count()
        if zoom >= POINTS_ZOOM or total <= POINTS_LIMIT:
            fields = ["code", "lat", "lng", "category_id", "status", "priority", "ward_id", "is_safety"]
            return Response({"mode": "points", "count": total,
                             "fields": ["id", "lat", "lng", "category", "status", "priority", "ward", "safety"],
                             "items": list(qs.values_list(*fields)[:POINTS_LIMIT * 4])})
        cell = 360 / 2 ** zoom / 5  # about 50 screen pixels: a 256-pixel map tile split five ways
        rows = (qs.annotate(cx=Floor(F("lng") / cell), cy=Floor(F("lat") / cell)).values("cx", "cy")
                .annotate(n=Count("id"), lat=Avg("lat"), lng=Avg("lng"),
                          safety=Count("id", filter=Q(is_safety=True)), high=Count("id", filter=Q(priority="High"))))
        return Response({"mode": "clusters", "count": total, "cellDeg": cell,
                         "fields": ["lat", "lng", "count", "safety", "high"],
                         "items": [[round(r["lat"], 6), round(r["lng"], 6), r["n"], r["safety"], r["high"]]
                                   for r in rows]})

    @extend_schema(summary="Download the filtered complaints as CSV (staff, up to 1 lakh rows)",
                   responses=OpenApiTypes.BINARY)
    @action(detail=False)
    def export(self, request):
        """Streams the rows, so a large export never builds up in memory. The list filters apply."""
        if request.user.role == R.CITIZEN:
            return Response({"detail": "Staff only."}, status=403)
        from apps.accounts.stepup import require_recent_sign_in

        require_recent_sign_in(request)  # auth plan A5: a bulk export of names and numbers
        qs = self.filter_queryset(Complaint.objects.select_related("category", "ward", "assigned_to"))
        wards = officer_wards(request.user)
        if wards is not None:
            qs = qs.filter(ward_id__in=wards)
        qs = qs.order_by("-created_at")
        head = ["ID", "Category", "Description", "Ward", "Ward name", "Status", "Priority", "Score", "Created", "Due",
                "Overdue", "Escalation level", "Assigned to", "Latitude", "Longitude", "Synthetic"]

        class Echo:
            def write(self, value):
                return value

        writer = csv.writer(Echo())

        def rows():
            yield "\ufeff" + writer.writerow(head)  # BOM: Excel opens Telugu and ₹ correctly
            for c in qs[:EXPORT_LIMIT].iterator(chunk_size=2000):
                yield writer.writerow([c.code, c.category.name, c.description, c.ward_id, c.ward.name, c.status,
                                       c.priority, round(c.priority_score, 1), c.created_at.isoformat(),
                                       c.due_at.isoformat(), "Yes" if c.is_overdue else "No", c.escalation_level,
                                       c.assigned_to.full_name if c.assigned_to_id else "", c.lat, c.lng,
                                       "Yes" if c.is_synthetic else "No"])

        resp = StreamingHttpResponse(rows(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="civicpulse-complaints.csv"'
        return resp

    # ---- write
    @extend_schema(summary="Submit a complaint (multipart form, photo optional)",
                   request=CreateComplaintSerializer, responses={201: OpenApiTypes.OBJECT})
    def create(self, request, *args, **kwargs):
        body = CreateComplaintSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        upload = data.pop("photo", None)
        photo = None
        if upload:
            try:
                photo, _exif = process_photo(upload, name_hint="complaint")
            except PhotoError as exc:
                return Response({"photo": [str(exc)]}, status=400)
        c = self.run(services.create_complaint, request=request, photo=photo, **data)
        return self.respond(Complaint.objects.get(pk=c.pk), status.HTTP_201_CREATED)

    @extend_schema(summary="Change status (rules depend on role)", request=StatusBody, responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, code=None):
        self.run(services.change_status, request=request, complaint=self.get_object(),
                 status=str(request.data.get("status", "")).strip(), note=str(request.data.get("note", "")))
        return self.respond(self.get_object())

    @extend_schema(summary="Assign to a field worker", request=AssignBody, responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["post"])
    def assign(self, request, code=None):
        self.run(services.assign, request=request, complaint=self.get_object(), staff=request.data.get("staff", ""))
        return self.respond(self.get_object())

    @extend_schema(summary="Escalate to the department head", request=EscalateBody, responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["post"])
    def escalate(self, request, code=None):
        self.run(services.escalate, request=request, complaint=self.get_object(),
                 reason=str(request.data.get("reason", "")))
        return self.respond(self.get_object())

    @extend_schema(summary="Move to another category / department (officer)", request=TransferBody,
                   responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["post"])
    def transfer(self, request, code=None):
        self.run(workflow.transfer, request=request, complaint=self.get_object(),
                 category=request.data.get("category", ""), reason=str(request.data.get("reason", "")))
        return self.respond(self.get_object())

    @extend_schema(summary="Citizen rates the work (1 to 5)", request=FeedbackBody, responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["post"])
    def feedback(self, request, code=None):
        self.run(workflow.rate, request=request, complaint=self.get_object(), rating=request.data.get("rating"),
                 feedback=str(request.data.get("feedback", "")))
        return self.respond(self.get_object())

    @extend_schema(summary="Citizen says it is not fixed (within 7 days)", request=ReopenBody,
                   responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["post"], url_path="reopen-request")
    def reopen_request(self, request, code=None):
        self.run(workflow.citizen_reopen, request=request, complaint=self.get_object(),
                 reason=str(request.data.get("reason", "")))
        return self.respond(self.get_object())

    @extend_schema(summary="Notes: staff see all, the citizen sees comments; POST adds one", request=NoteBody,
                   responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get", "post"])
    def notes(self, request, code=None):
        c = self.get_object()
        if request.method == "POST":
            internal = request.data.get("internal", True)
            internal = internal if isinstance(internal, bool) else str(internal).lower() in ("1", "true", "yes")
            self.run(workflow.add_note, request=request, complaint=c, text=str(request.data.get("text", "")),
                     internal=internal)
        return Response({"notes": self.run(workflow.list_notes, user=request.user, c=c)},
                        status=status.HTTP_201_CREATED if request.method == "POST" else status.HTTP_200_OK)

    def run(self, fn, **kwargs):
        try:
            return fn(**kwargs)
        except services.WorkflowError as exc:
            raise WorkflowAPIError(exc.message, exc.status) from exc


class WorkflowAPIError(APIException):
    """A broken workflow rule, returned as {"detail": "..."} with 400 or 403."""

    def __init__(self, message, status_code):
        super().__init__(detail=message)
        self.status_code = status_code
