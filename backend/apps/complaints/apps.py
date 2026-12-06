from django.apps import AppConfig


class ComplaintsConfig(AppConfig):
    """Complaints, status history, assignment, evidence."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.complaints"
    label = "complaints"

    def ready(self):
        # any change to a complaint or its timeline makes cached dashboard numbers out of date (phase P6)
        from django.db.models.signals import post_delete, post_save

        from apps.core.datacache import bump

        from .models import Complaint, StatusEvent

        for model in (Complaint, StatusEvent):
            post_save.connect(bump, sender=model, dispatch_uid=f"bump-{model.__name__}-save")
            post_delete.connect(bump, sender=model, dispatch_uid=f"bump-{model.__name__}-delete")
