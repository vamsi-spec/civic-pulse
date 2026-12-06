"""Ward scoping for ward officers (production phase P2): an officer works only on complaints in their wards.

Switched on by OFFICER_WARD_SCOPING (default: on in production, off in the demo, where one officer shows the city).
City-wide aggregates (dashboard counts, hotspots, forecasts) stay visible to every staff role.
"""

from django.conf import settings

from .models import User


def officer_wards(user):
    """Set of ward numbers the user is limited to, or None when not limited."""
    if not getattr(settings, "OFFICER_WARD_SCOPING", False) or getattr(user, "role", None) != User.Role.OFFICER:
        return None
    return set(user.wards.values_list("number", flat=True))


def allowed(user, ward_id):
    wards = officer_wards(user)
    return wards is None or ward_id in wards
