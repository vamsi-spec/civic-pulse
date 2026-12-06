"""
What kind of installation this is (setting APP_MODE):

* demo        synthetic data, demo clock, demo accounts with a shared password, "reset demo" and seed commands
* production  real data only; every demo tool is switched off and refuses to run

Production settings (civicpulse.settings.prod) default to production; a separate demo environment sets APP_MODE=demo.
"""

from django.conf import settings

DEMO_ONLY = "This demo tool is switched off on a production installation (APP_MODE=production)."


def is_production():
    return getattr(settings, "APP_MODE", "demo") == "production"
