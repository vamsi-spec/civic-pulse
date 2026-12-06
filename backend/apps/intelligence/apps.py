from django.apps import AppConfig


class IntelligenceConfig(AppConfig):
    """Priority, alerts, hotspots, duplicates, recurrence, relationships, equity."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.intelligence"
    label = "intelligence"
