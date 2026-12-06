from django.apps import AppConfig


class SimulationConfig(AppConfig):
    """Resource allocation simulator."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.simulation"
    label = "simulation"
