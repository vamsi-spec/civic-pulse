from django.apps import AppConfig


class PrivacyConfig(AppConfig):
    """Personal data duties under the DPDP Act 2023 and DPDP Rules 2025 (production phase P7)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.privacy"
    label = "privacy"
