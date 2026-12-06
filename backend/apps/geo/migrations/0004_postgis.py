"""
PostGIS (production phase P6): computed geometry columns with spatial indexes for wards and complaints.

The columns are GENERATED from the existing data (ward GeoJSON, complaint lat/lng), so Django code that saves
wards and complaints needs no change and the geometry can never disagree with the stored values.
Does nothing on a database server without PostGIS (the app then keeps using Shapely).
"""

from django.db import migrations

FORWARD = [
    "CREATE EXTENSION IF NOT EXISTS postgis",
    """ALTER TABLE geo_ward ADD COLUMN IF NOT EXISTS geom geometry(Geometry, 4326) GENERATED ALWAYS AS (
           CASE WHEN boundary ? 'type' THEN ST_SetSRID(ST_GeomFromGeoJSON(boundary::text), 4326) END) STORED""",
    "CREATE INDEX IF NOT EXISTS geo_ward_geom_gist ON geo_ward USING GIST (geom)",
    """ALTER TABLE complaints_complaint ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326)
           GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lng, lat), 4326)) STORED""",
    "CREATE INDEX IF NOT EXISTS complaints_geom_gist ON complaints_complaint USING GIST (geom)",
    "CREATE INDEX IF NOT EXISTS complaints_geog_gist ON complaints_complaint USING GIST ((geom::geography))",
]
BACKWARD = [
    "DROP INDEX IF EXISTS complaints_geog_gist",
    "DROP INDEX IF EXISTS complaints_geom_gist",
    "ALTER TABLE complaints_complaint DROP COLUMN IF EXISTS geom",
    "DROP INDEX IF EXISTS geo_ward_geom_gist",
    "ALTER TABLE geo_ward DROP COLUMN IF EXISTS geom",
]


def available(connection):
    if connection.vendor != "postgresql":
        return False
    with connection.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'postgis'")
        return cur.fetchone() is not None


def forwards(apps, schema_editor):
    if not available(schema_editor.connection):
        print("\n  PostGIS is not installed on this database server: spatial queries stay in Python (Shapely).")
        return
    with schema_editor.connection.cursor() as cur:
        for sql in FORWARD:
            cur.execute(sql)


def backwards(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cur:
        for sql in BACKWARD:
            cur.execute(sql)


class Migration(migrations.Migration):
    dependencies = [
        ("geo", "0003_ward_population_estimated_lgd_code"),
        ("complaints", "0004_workflow_p3"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
