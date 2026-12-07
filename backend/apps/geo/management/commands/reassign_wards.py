"""
Put existing complaints in the ward their location lies in now, after ward boundaries changed
(new ward file loaded with import_master_data, e.g. GVMC's 98 -> 120 ward delimitation). Runbook:
docs/runbooks/add-ward-or-department.md.

    python manage.py reassign_wards            # report only: how many complaints would move, from which ward to which
    python manage.py reassign_wards --commit   # apply, in one transaction, and record it in the audit log

New complaints always get their ward from the current boundaries. Complaints outside every ward keep the ward they
have. The ward population and density stored on each complaint (the context when it was reported) are not changed.
Needs PostGIS (phase P6).
"""

from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.core import clock
from apps.core.models import AuditLog
from apps.geo.spatial import EDGE_TOLERANCE_M, has_postgis

# Each complaint's ward now: the ward containing the point, else the nearest ward within EDGE_TOLERANCE_M metres
# (the same rule as for new complaints, apps/geo/spatial.ward_at).
NOW = """
SELECT c.id, c.ward_id, COALESCE(
    (SELECT w.number FROM geo_ward w WHERE w.geom IS NOT NULL AND ST_Covers(w.geom, c.geom)
     ORDER BY w.number LIMIT 1),
    (SELECT w.number FROM geo_ward w WHERE w.geom IS NOT NULL
     AND ST_DWithin(w.geom::geography, c.geom::geography, %s)
     ORDER BY w.geom::geography <-> c.geom::geography LIMIT 1)) AS now_ward
FROM complaints_complaint c
"""


def moves():
    with connection.cursor() as cur:
        cur.execute(NOW, [EDGE_TOLERANCE_M])
        rows = cur.fetchall()
    changes = [(cid, old, new) for cid, old, new in rows if new is not None and new != old]
    outside = sum(1 for _, _, new in rows if new is None)
    return len(rows), changes, outside


class Command(BaseCommand):
    help = "Move complaints to the ward their location lies in now (after new ward boundaries were loaded)."

    def add_arguments(self, parser):
        parser.add_argument("--commit", action="store_true", help="apply the changes (default: report only)")

    def handle(self, *args, **opts):
        if not has_postgis():
            raise CommandError("This needs PostGIS (migration geo/0004). Run it on the Docker database.")
        total, changes, outside = moves()
        pairs = Counter((old, new) for _, old, new in changes)
        self.stdout.write(f"{total} complaints checked: {len(changes)} would change ward, {outside} lie outside "
                          f"every ward (they keep their ward).")
        for (old, new), n in sorted(pairs.items(), key=lambda kv: -kv[1])[:40]:
            self.stdout.write(f"  ward {old:>3} -> ward {new:>3}: {n}")
        if len(pairs) > 40:
            self.stdout.write(f"  … and {len(pairs) - 40} more ward pairs")
        if not opts["commit"]:
            self.stdout.write("Nothing changed. Run again with --commit to apply.")
            return
        if not changes:
            self.stdout.write(self.style.SUCCESS("Every complaint is already in the right ward."))
            return
        with transaction.atomic(), connection.cursor() as cur:
            for (old, new), _ in pairs.items():
                ids = [cid for cid, o, n in changes if (o, n) == (old, new)]
                cur.execute("UPDATE complaints_complaint SET ward_id = %s WHERE id = ANY(%s)", [new, ids])
            AuditLog.objects.create(at=clock.now(), actor=None, actor_name="system", role="",
                                    action="Wards reassigned", entity="Complaint", entity_id="many",
                                    details=f"{len(changes)} complaints moved to the ward of their location "
                                            f"({len(pairs)} ward pairs) after new ward boundaries")
        self.stdout.write(self.style.SUCCESS(f"{len(changes)} complaints moved. Now run: python manage.py "
                                             "run_job hotspots && python manage.py run_job forecasts"))
