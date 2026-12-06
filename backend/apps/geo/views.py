from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Ward, WeatherDay


def ward_properties(w):
    return {
        "id": w.number, "number": w.number, "name": w.name, "zone": w.zone, "population": w.population,
        "populationEstimated": w.population_estimated, "areaKm2": w.area_km2, "density": w.density,
        "lgdCode": w.lgd_code,
    }


@extend_schema(tags=["reference"], summary="Wards (properties only)", responses=OpenApiTypes.OBJECT)
class WardList(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response([ward_properties(w) for w in Ward.objects.all()])


@extend_schema(tags=["reference"], summary="Ward boundaries (GeoJSON FeatureCollection)", responses=OpenApiTypes.OBJECT)
class WardGeoJSON(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        features = [
            {"type": "Feature", "properties": ward_properties(w), "geometry": w.boundary} for w in Ward.objects.all()
        ]
        return Response({"type": "FeatureCollection", "features": features})


class WeatherSerializer(serializers.ModelSerializer):
    rainfallMm = serializers.FloatField(source="rainfall_mm")
    tempMax = serializers.FloatField(source="temp_max_c")
    forecast = serializers.BooleanField(source="is_forecast")

    class Meta:
        model = WeatherDay
        fields = ["date", "rainfallMm", "tempMax", "humidity", "forecast", "source"]


@extend_schema(tags=["reference"], summary="Daily weather (rainfall, temperature, humidity)")
class WeatherList(generics.ListAPIView):
    serializer_class = WeatherSerializer
    permission_classes = [AllowAny]
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        qs = WeatherDay.objects.all()
        start, end = self.request.query_params.get("from"), self.request.query_params.get("to")
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
        return qs
