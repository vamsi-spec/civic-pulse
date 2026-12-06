from django.apps import AppConfig


class ForecastingConfig(AppConfig):
    """Forecast features, baselines and models."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.forecasting"
    label = "forecasting"
