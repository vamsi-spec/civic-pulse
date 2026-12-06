from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """In-app notifications (the bell). SMS and email channels are added in production phase P4."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
    label = "notifications"
