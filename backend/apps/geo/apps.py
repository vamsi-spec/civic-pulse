from django.apps import AppConfig


class GeoConfig(AppConfig):
    """Wards and weather."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.geo"
    label = "geo"
