"""
The system's "now".

The demo data stops on its reference date (7 Nov 2026). If the server used the real date, every open
complaint would turn overdue overnight. With DEMO_CLOCK=1 (the default here) the server clock starts at the
reference date when seed_demo runs and then moves forward in real time, like the frontend's demoNow().
Set DEMO_CLOCK=0 for a real deployment.
"""

import time
from datetime import datetime

from django.conf import settings
from django.utils import timezone

_cache = {"anchor": None, "checked": 0.0}
CHECK_EVERY_S = 60


def _parse(value):
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")) if value else None


def _anchor():
    """(reference date, real time when the demo data was seeded) or None."""
    if time.monotonic() - _cache["checked"] > CHECK_EVERY_S:
        from .models import SystemConfig

        meta = SystemConfig.objects.filter(key="dataset_meta").values_list("data", flat=True).first() or {}
        seeded = _parse(meta.get("seededAt"))
        _cache["anchor"] = (_parse(settings.DEMO_REFERENCE_DATE), seeded) if seeded else None
        _cache["checked"] = time.monotonic()
    return _cache["anchor"]


def reset_cache():
    _cache["checked"] = 0.0


def now():
    real = timezone.now()
    if not getattr(settings, "DEMO_CLOCK", False):
        return real
    anchor = _anchor()
    if not anchor:
        return real
    reference, seeded = anchor
    return reference + (real - seeded)
