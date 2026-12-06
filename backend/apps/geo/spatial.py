"""
Spatial queries in the database with PostGIS (production phase P6).

Migration geo/0004 adds a computed `geom` column (with a GiST index) to wards and complaints. When the database
server has no PostGIS, that migration does nothing and these helpers report has_postgis() == False; callers then
use the Python (Shapely) path they always had.
"""

from django.db import connection
from django.db.models import BooleanField
from django.db.models.expressions import RawSQL

_checked = {}
EDGE_TOLERANCE_M = 50  # ward borders are simplified: a point in a hairline gap belongs to the nearest ward this close


def has_postgis():
    key = connection.settings_dict.get("NAME")
    if key not in _checked:
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT 1 FROM information_schema.columns "
                            "WHERE table_name = 'complaints_complaint' AND column_name = 'geom'")
                _checked[key] = cur.fetchone() is not None
        except Exception:
            _checked[key] = False
    return _checked[key]


def ward_at(lat, lng):
    """Number of the ward that contains the point (or the nearest one within 50 m), else None."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT number FROM geo_ward WHERE geom IS NOT NULL "
            "AND ST_Covers(geom, ST_SetSRID(ST_MakePoint(%s, %s), 4326)) ORDER BY number LIMIT 1", [lng, lat])
        row = cur.fetchone()
        if row:
            return row[0]
        cur.execute(
            "SELECT number FROM geo_ward WHERE geom IS NOT NULL "
            "AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s) "
            "ORDER BY geom::geography <-> ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography LIMIT 1",
            [lng, lat, EDGE_TOLERANCE_M, lng, lat])
        row = cur.fetchone()
    return row[0] if row else None


def within(meters, lat, lng):
    """Filter expression: complaints within `meters` of the point, using the spatial index.

        Complaint.objects.filter(within(150, 17.73, 83.30), category_id="pothole")
    """
    return RawSQL('ST_DWithin("complaints_complaint"."geom"::geography, '
                  "ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s)",
                  (lng, lat, meters), output_field=BooleanField())
