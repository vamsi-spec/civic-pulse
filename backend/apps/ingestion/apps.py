from django.apps import AppConfig


class IngestionConfig(AppConfig):
    """CSV import and data-quality reports."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ingestion"
    label = "ingestion"
