"""
Dataset export generated from the database (server version of scripts/export-dataset.mjs).
Writes CSV files, a data dictionary and manifest.json to MEDIA_ROOT/dataset/, so the published dataset
includes everything that happened in the live system.
"""

import csv
import io
import json
from collections import defaultdict
from pathlib import Path

from django.conf import settings

from apps.accounts.models import User
from apps.complaints.models import Complaint, Evidence, StatusEvent
from apps.complaints.representation import iso
from apps.core import clock
from apps.core.models import Category, Department, SystemConfig
from apps.geo.models import Ward, WeatherDay
from apps.intelligence.models import DuplicateCandidate, Hotspot, HotspotRun, RecurrenceLink

DICTIONARY = [
    ("complaints.csv", "complaint_id", "string", "Unique ID, format CP-AP-NNNNN"),
    ("complaints.csv", "category", "string", "Issue type (see categories.csv)"),
    ("complaints.csv", "department", "string", "Responsible department (see departments.csv)"),
    ("complaints.csv", "description", "string", "Citizen description (synthetic, template-based for seeded rows)"),
    ("complaints.csv", "latitude / longitude", "float", "WGS84 location of the issue"),
    ("complaints.csv", "ward_no / ward_name", "int / string", "Ward containing the point"),
    ("complaints.csv", "source_channel", "string", "Mobile App, Web Portal, Call Centre, Ward Secretariat"),
    ("complaints.csv", "created_at", "ISO datetime", "When the complaint was registered"),
    ("complaints.csv", "sla_due_at", "ISO datetime", "created_at + category SLA hours"),
    ("complaints.csv", "resolved_at / closed_at", "ISO datetime", "Field completion / reviewer verification"),
    ("complaints.csv", "status", "string", "Open, Assigned, In Progress, Resolved, Closed, Reopened, Merged"),
    ("complaints.csv", "resolution_hours", "float", "resolved_at − created_at in hours"),
    ("complaints.csv", "is_overdue", "0/1", "1 if resolved (or still open) after sla_due_at"),
    ("complaints.csv", "is_safety", "0/1", "Public-safety issue (category or keyword rule)"),
    ("complaints.csv", "group_id / report_count", "string / int", "Duplicate group and number of reports in it"),
    ("complaints.csv", "duplicate_of", "string", "Original complaint this one duplicates (planted or confirmed)"),
    ("complaints.csv", "recurrence_of", "string", "Earlier closed complaint this one repeats (planted or detected)"),
    ("complaints.csv", "hotspot_id", "string", "Hotspot of the current hotspot run"),
    ("complaints.csv", "priority_score / priority_level", "float / string", "Explainable score 0–100 and band"),
    ("complaints.csv", "pc_*", "float 0–1",
     "Priority components: severity, overdue, recurrence, population, reports"),
    ("complaints.csv", "rainfall_mm_day / rainfall_mm_3day / temp_max_c", "float", "Weather when reported"),
    ("complaints.csv", "ward_population / ward_density_per_km2", "int", "Population and density of the ward"),
    ("complaints.csv", "photo_file / photo_source / photo_license / photo_author", "string", "Photo and attribution"),
    ("complaints.csv", "assigned_staff_id", "string", "Pseudonymous staff ID (no real persons)"),
    ("complaints.csv", "is_synthetic", "0/1", "1 for generated demo data, 0 for complaints entered in the live system"),
    ("status_history.csv", "complaint_id, seq, status, changed_at, actor_type, note", "mixed", "Status trail"),
    ("wards.csv", "ward_no … boundary_wkt", "mixed", "Ward polygons with population and outside indicators"),
    ("weather_daily.csv", "date, rainfall_mm, temp_max_c, humidity_pct", "mixed", "Daily weather"),
    ("evidence.csv", "evidence_id … review_status", "mixed", "Before/after repair evidence with automatic checks"),
    ("ground_truth_*.csv", "—", "mixed", "Labels planted by the generator; used only for evaluation"),
    ("duplicate_candidates.csv", "pair_id … status", "mixed", "Pairs scored by the duplicate detector"),
]


def _csv(rows, cols):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow(["" if r.get(c) is None else r.get(c) for c in cols])
    return "﻿" + buf.getvalue()


def folder():
    return Path(settings.MEDIA_ROOT) / "dataset"


def export():
    out = folder()
    out.mkdir(parents=True, exist_ok=True)
    files = []

    def write(name, rows, cols=None):
        cols = cols or (list(rows[0]) if rows else [])
        text = _csv(rows, cols)
        (out / name).write_text(text, encoding="utf-8")
        files.append({"file": name, "rows": len(rows), "columns": len(cols), "bytes": len(text.encode("utf-8"))})

    staff = dict(User.objects.exclude(staff_code="").values_list("id", "staff_code"))
    run = HotspotRun.objects.filter(is_current=True).order_by("-created_at").first()
    hot = dict(Hotspot.members.through.objects.filter(hotspot__run=run)
               .values_list("complaint_id", "hotspot__code")) if run else {}
    qs = Complaint.objects.select_related("ward", "group", "duplicate_of", "recurrence_of").order_by("created_at")
    rows = []
    for c in qs:
        pc, cr = c.priority_components or {}, c.photo_credit or {}
        rows.append({
            "complaint_id": c.code, "category": c.category_id, "department": c.department_id,
            "description": c.description, "latitude": c.lat, "longitude": c.lng, "ward_no": c.ward_id,
            "ward_name": c.ward.name, "source_channel": c.source, "created_at": iso(c.created_at),
            "sla_due_at": iso(c.due_at), "resolved_at": iso(c.resolved_at), "closed_at": iso(c.closed_at),
            "status": c.status, "resolution_hours": c.resolution_hours, "is_overdue": int(c.is_overdue),
            "is_safety": int(c.is_safety), "group_id": c.group.code if c.group_id else None,
            "report_count": c.report_count, "duplicate_of": c.duplicate_of.code if c.duplicate_of_id else None,
            "recurrence_of": c.recurrence_of.code if c.recurrence_of_id else None, "hotspot_id": hot.get(c.id),
            "priority_score": c.priority_score, "priority_level": c.priority,
            **{f"pc_{k}": pc.get(k) for k in ("severity", "overdue", "recurrence", "population", "reports")},
            "rainfall_mm_day": c.rainfall_mm_day, "rainfall_mm_3day": c.rainfall_mm_3day, "temp_max_c": c.temp_max_c,
            "ward_population": c.ward_population, "ward_density_per_km2": c.ward_density,
            "photo_file": c.photo.name if c.photo else c.photo_url,
            "photo_source": cr.get("sourceName", "Illustration" if not c.photo else "Citizen upload"),
            "photo_license": cr.get("license", ""), "photo_author": cr.get("author", ""),
            "assigned_staff_id": staff.get(c.assigned_to_id, ""), "is_synthetic": int(c.is_synthetic),
        })
    write("complaints.csv", rows)

    first_by = {}
    hist = []
    for e in StatusEvent.objects.select_related("complaint", "by").order_by("complaint__created_at", "at", "id"):
        seq = first_by[e.complaint_id] = first_by.get(e.complaint_id, 0) + 1
        role = "citizen" if seq == 1 else (e.by.role if e.by_id else "staff")
        hist.append({"complaint_id": e.complaint.code, "seq": seq, "status": e.status, "changed_at": iso(e.at),
                     "actor_type": role, "note": e.note})
    write("status_history.csv", hist, ["complaint_id", "seq", "status", "changed_at", "actor_type", "note"])

    def wkt(geom):
        ring = (geom or {}).get("coordinates", [[]])[0]
        return "POLYGON((" + ", ".join(f"{x} {y}" for x, y in ring) + "))" if ring else ""

    write("wards.csv", [{"ward_no": w.number, "ward_name": w.name, "zone": w.zone, "population": w.population,
                         "area_km2": w.area_km2, "density_per_km2": w.density,
                         "drainage_coverage_pct": w.drainage_coverage_pct,
                         "road_density_km_per_km2": w.road_density_km_per_km2, "boundary_wkt": wkt(w.boundary)}
                        for w in Ward.objects.all()])
    write("weather_daily.csv", [{"date": d.date.isoformat(), "rainfall_mm": d.rainfall_mm, "temp_max_c": d.temp_max_c,
                                 "humidity_pct": d.humidity} for d in WeatherDay.objects.filter(is_forecast=False)])
    write("evidence.csv", [{
        "evidence_id": e.code, "complaint_id": e.complaint.code,
        "before_photo": e.before_photo.name if e.before_photo else e.before_photo_url,
        "after_photo": e.after_photo.name if e.after_photo else e.after_photo_url,
        "before_taken_at": iso(e.before_at), "after_taken_at": iso(e.after_at), "gps_lat": e.gps_lat,
        "gps_lng": e.gps_lng, "distance_from_complaint_m": e.distance_from_complaint_m,
        "check_location_ok": int(e.location_ok), "check_time_order_ok": int(e.time_order_ok),
        "check_exif_present": int(e.exif_present), "review_status": e.status, "notes": e.notes,
    } for e in Evidence.objects.select_related("complaint").order_by("code")])

    write("ground_truth_duplicates.csv", [{"complaint_id": a, "true_duplicate_of": b} for a, b in
                                          Complaint.objects.filter(duplicate_of__isnull=False)
                                          .values_list("code", "duplicate_of__code")],
          ["complaint_id", "true_duplicate_of"])
    write("ground_truth_recurrences.csv", [{"earlier_complaint_id": r.earlier.code, "later_complaint_id": r.later.code,
                                            "category": r.later.category_id, "gap_days": r.gap_days,
                                            "distance_m": r.distance_m, "review_status": r.review_status}
                                           for r in RecurrenceLink.objects.select_related("earlier", "later")],
          ["earlier_complaint_id", "later_complaint_id", "category", "gap_days", "distance_m", "review_status"])
    truth = HotspotRun.objects.filter(is_ground_truth=True).order_by("-created_at").first()
    write("ground_truth_hotspots.csv", [{"hotspot_id": h.code, "ward_no": h.ward_id, "center_lat": h.center_lat,
                                         "center_lng": h.center_lng, "dominant_category": h.dominant_category_id,
                                         "member_count": h.count} for h in (truth.hotspots.all() if truth else [])],
          ["hotspot_id", "ward_no", "center_lat", "center_lng", "dominant_category", "member_count"])
    pairs = DuplicateCandidate.objects.select_related("complaint_a", "complaint_b")
    write("duplicate_candidates.csv", [{"pair_id": d.code, "complaint_a": d.complaint_a.code,
                                        "complaint_b": d.complaint_b.code, "distance_m": d.distance_m,
                                        "time_gap_hours": d.time_gap_hours, "text_similarity": d.text_similarity,
                                        "score": d.score, "ground_truth": d.ground_truth, "status": d.status}
                                       for d in pairs],
          ["pair_id", "complaint_a", "complaint_b", "distance_m", "time_gap_hours", "text_similarity", "score",
           "ground_truth", "status"])
    write("categories.csv", [{"category": c.code, "name": c.name, "department": c.department_id,
                              "severity": c.severity, "sla_hours": c.sla_hours, "is_safety": int(c.is_safety)}
                             for c in Category.objects.order_by("code")])
    write("departments.csv", [{"department": d.code, "name": d.name} for d in Department.objects.order_by("code")])
    write("data_dictionary.csv", [dict(zip(["file", "field", "type", "description"], r, strict=True))
                                  for r in DICTIONARY], ["file", "field", "type", "description"])

    first_event = defaultdict(str)
    for cid, status in StatusEvent.objects.order_by("complaint_id", "at", "id").values_list("complaint_id", "status"):
        first_event.setdefault(cid, status)
    codes = [r["complaint_id"] for r in rows]
    meta = SystemConfig.objects.filter(key="dataset_meta").values_list("data", flat=True).first() or {}
    manifest = {
        "name": "CivicPulse-VSKP grievance dataset (exported from the live database)", "version": "1.1",
        "generatedAt": iso(clock.now()), "seed": meta.get("seed"), "city": meta.get("city", "Visakhapatnam (GVMC)"),
        "period": {"from": rows[0]["created_at"][:10] if rows else None,
                   "to": rows[-1]["created_at"][:10] if rows else None},
        "weatherSource": meta.get("weatherSource", "unknown"),
        "license": "CC BY 4.0 (synthetic data, no real persons)", "files": files,
        "quality": {
            "uniqueIds": len(set(codes)) == len(codes),
            "missingCoordinates": sum(1 for r in rows if r["latitude"] is None or r["longitude"] is None),
            "coordinatesInsideCity": sum(1 for r in rows
                                         if 17.6 < r["latitude"] < 17.9 and 83.1 < r["longitude"] < 83.4),
            "missingCreatedAt": sum(1 for r in rows if not r["created_at"]),
            "resolvedBeforeCreated": sum(1 for r in rows if r["resolved_at"] and r["resolved_at"] < r["created_at"]),
            "historyStartsWithSubmitted": all(first_event.get(c.id) == "Submitted" for c in qs),
            "closedWithoutResolvedAt": sum(1 for r in rows if r["status"] == "Closed" and not r["resolved_at"]),
            "liveRecords": sum(1 for r in rows if not r["is_synthetic"]),
        },
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
