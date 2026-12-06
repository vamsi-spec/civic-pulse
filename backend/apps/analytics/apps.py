from django.apps import AppConfig


class AnalyticsConfig(AppConfig):
    """KPIs, trends and recommended actions."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.analytics"
    label = "analytics"
