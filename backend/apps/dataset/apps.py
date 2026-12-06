from django.apps import AppConfig


class DatasetConfig(AppConfig):
    """Dataset export."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.dataset"
    label = "dataset"
