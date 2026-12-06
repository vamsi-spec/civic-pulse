from django.contrib import admin

from .models import ForecastRun, ModelVersion


@admin.register(ModelVersion)
class ModelVersionAdmin(admin.ModelAdmin):
    list_display = ["created_at", "kind", "horizon_days", "algorithm", "is_active", "file_path"]
    list_filter = ["kind", "horizon_days", "algorithm", "is_active"]


@admin.register(ForecastRun)
class ForecastRunAdmin(admin.ModelAdmin):
    list_display = ["created_at", "data_until", "duration_s", "is_current"]
    exclude = ["payload"]
