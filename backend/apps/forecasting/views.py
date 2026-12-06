from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsStaff

from .jobs import current_forecasts


@extend_schema(tags=["forecasting"])
class Forecasts(APIView):
    permission_classes = [IsStaff]

    @extend_schema(summary="Ward × category forecasts for 7, 14 and 30 days, risk levels and model comparison",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(current_forecasts())


@extend_schema(tags=["forecasting"])
class WardForecast(APIView):
    permission_classes = [IsStaff]

    @extend_schema(summary="Forecast for one ward", responses=OpenApiTypes.OBJECT)
    def get(self, request, number):
        ward = next((w for w in current_forecasts()["wards"] if w["ward"] == number), None)
        if ward is None:
            return Response({"detail": f"No forecast for ward {number}."}, status=404)
        return Response(ward)


@extend_schema(tags=["forecasting"])
class ForecastEvaluation(APIView):
    permission_classes = [IsStaff]

    @extend_schema(summary="Baselines vs models (MAE, RMSE) on the held-out weeks, per horizon",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        f = current_forecasts()
        return Response({"split": f.get("split"), "modelByHorizon": f.get("modelByHorizon"),
                         "evaluation": f.get("evaluation"), "source": f.get("source")})
