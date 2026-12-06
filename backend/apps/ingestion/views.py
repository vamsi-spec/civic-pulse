from drf_spectacular.utils import OpenApiTypes, extend_schema, inline_serializer
from rest_framework import parsers, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAdmin

from . import importer
from .models import ImportBatch

MAX_CSV_BYTES = 5 * 1024 * 1024


@extend_schema(tags=["admin"])
class Imports(APIView):
    permission_classes = [IsAdmin]
    parser_classes = [parsers.MultiPartParser, parsers.FormParser, parsers.JSONParser]

    @extend_schema(summary="Import batches, newest first", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response([importer.batch_dict(b) for b in ImportBatch.objects.order_by("-at")])

    @extend_schema(summary="Upload a complaints CSV (file, or JSON {file_name, csv}) and get the validation report",
                   request=inline_serializer("ImportUpload", {"file": serializers.FileField(required=False),
                                                              "csv": serializers.CharField(required=False),
                                                              "file_name": serializers.CharField(required=False)}),
                   responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        upload = request.FILES.get("file")
        if upload:
            if upload.size > MAX_CSV_BYTES:
                return Response({"detail": "CSV is larger than 5 MB."}, status=400)
            from apps.core.virus import UploadRejected, scan  # phase P7

            try:
                scan(upload, "file")
            except UploadRejected as exc:
                return Response({"detail": str(exc)}, status=400)
            text, name = upload.read().decode("utf-8-sig", errors="replace"), upload.name
        else:
            text, name = str(request.data.get("csv", "")), str(request.data.get("file_name") or "upload.csv")
        if not text.strip():
            return Response({"detail": "Send a CSV file."}, status=400)
        if not name.lower().endswith(".csv"):
            return Response({"detail": "Please choose a .csv file."}, status=400)
        batch, report = importer.create_batch(request=request, file_name=name, text=text)
        return Response({"batch": importer.batch_dict(batch), "report": report}, status=201)


@extend_schema(tags=["admin"])
class ImportDetail(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="One import batch with its row-by-row report", responses=OpenApiTypes.OBJECT)
    def get(self, request, code):
        batch = ImportBatch.objects.filter(code__iexact=code).first()
        if batch is None:
            return Response({"detail": f"Import {code} not found."}, status=404)
        rows = [{**r.data, "complaintCreated": r.complaint.code if r.complaint_id else None}
                for r in batch.row_set.select_related("complaint").order_by("row_number")]
        return Response({"batch": importer.batch_dict(batch), "rows": rows})


@extend_schema(tags=["admin"])
class ImportCommit(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Create complaints from the batch's valid rows (problem rows stay in the batch)",
                   request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request, code):
        batch = ImportBatch.objects.filter(code__iexact=code).first()
        if batch is None:
            return Response({"detail": f"Import {code} not found."}, status=404)
        try:
            created = importer.commit(request=request, batch=batch)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        batch.refresh_from_db()
        return Response({"batch": importer.batch_dict(batch), "created": [c.code for c in created]})
