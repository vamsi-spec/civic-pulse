"""Geography helpers: distances and point-in-ward lookup (Shapely, no GIS database needed)."""

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_M = 6_371_000


def haversine_m(lat1, lng1, lat2, lng2):
    """Great-circle distance in metres between two lat/lng points."""
    p1, p2 = radians(lat1), radians(lat2)
    dlat, dlng = p2 - p1, radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(p1) * cos(p2) * sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_M * asin(sqrt(a))


class WardLocator:
    """Finds which ward polygon contains a point. Build once, query many times.

    wards: iterable of (ward_id, geojson_geometry)
    """

    EDGE_TOLERANCE_DEG = 0.00045  # about 50 m at Visakhapatnam's latitude

    def __init__(self, wards):
        from shapely.geometry import shape  # imported here so distance helpers work without Shapely
        from shapely.prepared import prep

        shapes = [(ward_id, shape(geom)) for ward_id, geom in wards if geom]
        self._wards = [(ward_id, prep(g)) for ward_id, g in shapes]
        self._shapes = shapes

    def find(self, lat, lng):
        from shapely.geometry import Point

        pt = Point(lng, lat)  # GeoJSON order is (longitude, latitude)
        for ward_id, poly in self._wards:
            if poly.covers(pt):
                return ward_id
        # Ward borders are simplified (about 5 m), so neighbouring wards can leave hairline gaps;
        # a point in such a gap, or just outside the city edge, belongs to the nearest ward within ~50 m.
        if not self._shapes:
            return None
        ward_id, dist = min(((w, g.distance(pt)) for w, g in self._shapes), key=lambda x: x[1])
        return ward_id if dist <= self.EDGE_TOLERANCE_DEG else None
