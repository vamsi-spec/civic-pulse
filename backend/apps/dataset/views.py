from django.conf import settings
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAdmin
from apps.core.audit import record

from . import export


def _with_urls(request, manifest):
    base = request.build_absolute_uri("/" + settings.MEDIA_URL.lstrip("/") + "dataset/")
    return {**manifest, "baseUrl": base}


@extend_schema(tags=["dataset"])
class Manifest(APIView):
    """Manifest of the exported dataset. Exports once if nothing has been exported yet."""

    permission_classes = [AllowAny]

    @extend_schema(summary="Dataset manifest (files, row counts, quality checks)", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        import json

        path = export.folder() / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else export.export()
        return Response(_with_urls(request, manifest))


@extend_schema(tags=["dataset"])
class Dictionary(APIView):
    permission_classes = [AllowAny]

    @extend_schema(summary="Data dictionary rows", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response([dict(zip(["file", "field", "type", "description"], r, strict=True))
                         for r in export.DICTIONARY])


@extend_schema(tags=["dataset"])
class Export(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Regenerate the dataset files from the database (admin)", request=None,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        manifest = export.export()
        rows = next((f["rows"] for f in manifest["files"] if f["file"] == "complaints.csv"), 0)
        record(request, "Dataset exported", "Dataset", "-", f"{rows} complaints, {len(manifest['files'])} files")
        return Response(_with_urls(request, manifest))
