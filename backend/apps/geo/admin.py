from django.contrib import admin

from .models import Ward, WeatherDay


@admin.register(Ward)
class WardAdmin(admin.ModelAdmin):
    list_display = ["number", "name", "zone", "population", "area_km2", "density", "drainage_coverage_pct"]
    list_filter = ["zone"]
    search_fields = ["name"]
    exclude = ["boundary"]  # large JSON; edited through the import tools instead


@admin.register(WeatherDay)
class WeatherDayAdmin(admin.ModelAdmin):
    list_display = ["date", "rainfall_mm", "temp_max_c", "humidity", "is_forecast", "source"]
    list_filter = ["is_forecast", "source"]
    date_hierarchy = "date"
