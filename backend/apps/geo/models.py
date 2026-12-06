from django.db import models


class Ward(models.Model):
    """A GVMC ward. The boundary is stored as a GeoJSON geometry; spatial work is done in Python (Shapely)."""

    number = models.PositiveIntegerField(primary_key=True)
    name = models.CharField(max_length=80)
    zone = models.CharField(max_length=30, blank=True)
    population = models.PositiveIntegerField(default=0)
    area_km2 = models.FloatField(default=0)
    density = models.PositiveIntegerField(default=0, help_text="People per km²")
    boundary = models.JSONField(default=dict, help_text="GeoJSON geometry (Polygon or MultiPolygon)")
    population_estimated = models.BooleanField(
        default=False, help_text="True when the population is an estimate (no official ward-level count).")
    lgd_code = models.CharField(max_length=20, blank=True, help_text="Local Government Directory ward code")
    # outside need indicators used by the fairness analysis (demo values until real ones are imported)
    drainage_coverage_pct = models.FloatField(null=True, blank=True)
    road_density_km_per_km2 = models.FloatField(null=True, blank=True)
    indicator_source = models.CharField(max_length=120, blank=True)
    indicator_date = models.CharField(max_length=20, blank=True)
    indicator_missingness = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return f"{self.number}. {self.name}"


class WeatherDay(models.Model):
    """Daily weather for the city. Rainfall is used as a context feature for drainage forecasting."""

    date = models.DateField(unique=True)
    rainfall_mm = models.FloatField(default=0)
    temp_max_c = models.FloatField(null=True, blank=True)
    humidity = models.FloatField(null=True, blank=True)
    is_forecast = models.BooleanField(default=False)
    source = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return f"{self.date}: {self.rainfall_mm} mm"
