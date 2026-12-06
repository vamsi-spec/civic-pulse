"""
CSV import of complaints from other channels (call centre, ward secretariat exports).

Two steps, so nothing is lost or half-imported:
  1. validate – every row is checked and the report is stored (ImportBatch + ImportRow)
  2. commit   – valid rows become complaints; problem rows stay in the batch for correction

Rules (same as the Data Import page): required columns; category matched by name or alias (a partial match is
accepted with a warning); description present; coordinates inside a city ward; date as YYYY-MM-DD [HH:MM];
complaint_id not already imported or repeated in the file.
"""

import csv
import io
import re
from collections import Counter
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction

from analytics_engine import priority, safety
from analytics_engine.geo import WardLocator
from apps.complaints.models import Complaint, StatusEvent
from apps.complaints.representation import iso
from apps.complaints.services import next_code, raise_safety_alert, weather_context
from apps.core import clock
from apps.core.audit import record
from apps.core.models import Category, SystemConfig
from apps.geo.models import Ward

from .models import ImportBatch, ImportRow

REQUIRED = ["complaint_id", "category", "description", "latitude", "longitude", "reported_at"]
ALIASES = {
    "pothole": ["pothole", "pot hole", "potholes"], "road_damage": ["road damage", "damaged road", "road broken"],
    "drain_blockage": ["drain blockage", "drainage", "drain", "blocked drain"],
    "waterlogging": ["waterlogging", "water logging", "flooding", "flood"],
    "water_leakage": ["water leakage", "pipe leak", "leakage", "leak"],
    "no_water": ["no water supply", "no water", "water supply"],
    "streetlight": ["streetlight failure", "streetlight", "street light"],
    "garbage": ["garbage not collected", "garbage", "waste", "solid waste"],
    "open_manhole": ["open manhole", "manhole"],
    "exposed_wire": ["exposed electrical wire", "exposed wire", "live wire", "electric wire"],
}
SOURCES = {s.value.lower(): s.value for s in Complaint.Source}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def map_category(value):
    """(category id, guessed?) or None."""
    if value in ALIASES:
        return value, False
    s = value.lower().strip().replace("_", " ")
    for cid, words in ALIASES.items():
        if s in words:
            return cid, False
    for cid, words in ALIASES.items():
        if any(w in s for w in words):
            return cid, True
    return None


def parse_time(value):
    value = (value or "").strip()
    if not DATE.match(value):
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=ZoneInfo(settings.TIME_ZONE))
        except ValueError:
            continue
    return None


def read_csv(text):
    text = text.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(text))
    columns = [c.strip() for c in (reader.fieldnames or [])]
    rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader]
    return columns, rows


def known_external_ids():
    ids = set(Complaint.objects.values_list("code", flat=True))
    for data in ImportRow.objects.values_list("data", flat=True):
        if data.get("complaint_id"):
            ids.add(data["complaint_id"])
    return ids


def validate(text):
    columns, rows = read_csv(text)
    locator = WardLocator(Ward.objects.values_list("number", "boundary"))
    names = dict(Ward.objects.values_list("number", "name"))
    existing, seen, out = known_external_ids(), set(), []
    active = set(Category.objects.filter(is_active=True).values_list("code", flat=True))
    for i, r in enumerate(rows):
        issues, warnings = [], []
        cat = map_category(r.get("category", "")) if r.get("category") else None
        if cat and cat[0] not in active:
            cat = None
        if not r.get("category"):
            issues.append("Missing category")
        elif not cat:
            issues.append(f'Unknown category "{r["category"]}"')
        elif cat[1]:
            warnings.append(f"Category guessed as {cat[0]}")
        if not r.get("description"):
            issues.append("Missing description")
        ward = None
        try:
            lat, lng = float(r.get("latitude", "")), float(r.get("longitude", ""))
            number = locator.find(lat, lng)
            if number is None:
                issues.append("Outside city wards")
            else:
                ward = {"number": number, "name": names[number]}
        except ValueError:
            issues.append("Missing coordinates")
        if parse_time(r.get("reported_at")) is None:
            issues.append(f'Invalid date "{r.get("reported_at", "")}" (use YYYY-MM-DD HH:MM)')
        cid = r.get("complaint_id")
        if cid and (cid in seen or cid in existing):
            issues.append("Duplicate complaint ID")
        seen.add(cid)
        out.append({"line": i + 2, **r, "categoryId": cat[0] if cat else None, "ward": ward, "issues": issues,
                    "warnings": warnings, "ok": not issues})
    return {"missingCols": [c for c in REQUIRED if c not in columns], "columns": columns, "rows": out}


def issue_counts(rows):
    return dict(Counter(i.split(' "')[0].split(" (")[0] for r in rows for i in r["issues"]))


def create_batch(*, request, file_name, text):
    report = validate(text)
    rows = report["rows"]
    with transaction.atomic():
        batch = ImportBatch.objects.create(
            code=next_code(ImportBatch, "IB-", 3), file_name=file_name[:200], uploaded_by=request.user,
            uploaded_by_name=request.user.full_name, at=clock.now(), rows=len(rows),
            valid=sum(1 for r in rows if r["ok"]),
            issues={**issue_counts(rows), **({"Missing columns": report["missingCols"]} if report["missingCols"]
                                             else {})},
        )
        ImportRow.objects.bulk_create([ImportRow(batch=batch, row_number=r["line"], data=r, errors=r["issues"])
                                       for r in rows])
        record(request, "CSV validated", "Import", batch.code,
               f"{file_name}: {batch.valid} of {batch.rows} rows valid")
    return batch, report


def commit(*, request, batch):
    """Turn the batch's valid rows into complaints. Problem rows are kept, not dropped."""
    if batch.committed_at:
        raise ValueError(f"{batch.code} was already imported.")
    if batch.issues.get("Missing columns"):
        raise ValueError("The file is missing required columns; fix it and upload again.")
    cats = {c.code: c for c in Category.objects.select_related("department")}
    wards = {w.number: w for w in Ward.objects.all()}
    max_density = max((w.density for w in wards.values()), default=1) or 1
    weights = SystemConfig.current().get("weights") or priority.DEFAULT_WEIGHTS
    now, created = clock.now(), []
    with transaction.atomic():
        for row in batch.row_set.filter(complaint__isnull=True).order_by("row_number"):
            r = row.data
            if not r.get("ok"):
                continue
            cat, ward, at = cats[r["categoryId"]], wards[r["ward"]["number"]], parse_time(r["reported_at"])
            due = at + timedelta(hours=cat.sla_hours)
            keyword = safety.match(r["description"])
            is_safety = cat.is_safety or bool(keyword)
            comps = priority.components(severity=cat.severity, sla_hours=cat.sla_hours, density=ward.density,
                                        max_density=max_density,
                                        hours_past_due=max(0, (now - due).total_seconds() / 3600))
            value = priority.score(comps, weights)
            c = Complaint.objects.create(
                code=next_code(Complaint, "CP-AP-", 5), category=cat, department=cat.department,
                description=r["description"], lat=float(r["latitude"]), lng=float(r["longitude"]), ward=ward,
                address=f"{ward.name}, Visakhapatnam",
                citizen_name=f"Imported ({r['complaint_id'] or row.row_number})",
                source=SOURCES.get(r.get("source", "").lower(), Complaint.Source.CALL_CENTRE),
                status=Complaint.Status.OPEN,
                created_at=at, due_at=due, is_overdue=due < now, priority_components=comps, priority_score=value,
                priority=priority.band(value, safety=is_safety), is_safety=is_safety, ward_population=ward.population,
                ward_density=ward.density, is_synthetic=False, **weather_context(at.date()),
            )
            StatusEvent.objects.create(complaint=c, status="Submitted", at=at, by=request.user,
                                       by_name=request.user.full_name,
                                       note=f"Imported from {batch.file_name} ({r['complaint_id']})")
            if is_safety:
                why = "safety category" if cat.is_safety else "keyword match"
                raise_safety_alert(c, f"{cat.name} – imported ({why})")
            row.complaint = c
            row.save(update_fields=["complaint"])
            created.append(c)
        batch.committed_at = now
        batch.save(update_fields=["committed_at"])
        record(request, "CSV imported", "Import", batch.code,
               f"Imported {len(created)} of {batch.rows} rows from {batch.file_name} "
               f"({batch.rows - len(created)} flagged, kept in the batch)")
    from apps.intelligence.jobs import detect_duplicates_for, detect_recurrence_for

    for c in created:  # same checks as a complaint submitted online
        detect_duplicates_for(c)
        detect_recurrence_for(c)
    return created


def batch_dict(b):
    return {"id": b.code, "file": b.file_name, "uploadedBy": b.uploaded_by_name, "at": iso(b.at), "rows": b.rows,
            "valid": b.valid, "issues": b.issues, "synthetic": b.synthetic, "committedAt": iso(b.committed_at),
            "imported": b.row_set.filter(complaint__isnull=False).count()}
