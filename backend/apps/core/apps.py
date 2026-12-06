from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Departments, categories, configuration and audit log."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    label = "core"
