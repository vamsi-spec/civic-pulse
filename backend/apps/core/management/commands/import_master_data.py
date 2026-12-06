"""
Load the city's master data from editable files (production phase P1).

    python manage.py import_master_data                 # check the files and print a report (changes nothing)
    python manage.py import_master_data --commit        # apply the changes
    python manage.py import_master_data --dir /path     # another folder (default: backend/master_data/)

Files (see master_data/README.md):
  wards.geojson          ward boundaries; properties: number, zone, lgdCode (others ignored)
  ward_names.csv         ward_no,locality            optional; empty locality -> "Ward N"
  ward_population.csv    ward_no,population,source   optional; missing wards get an equal share of --city-population,
                                                      marked as an estimate
  departments.csv        code,name,head
  categories.csv         code,name,department,severity,sla_hours,is_safety,color
  staff.csv              name,email,phone,role,department,wards   (wards: numbers separated by ;)

Records are created or updated by their key (ward number, department code, category code, staff email).
Nothing is deleted: records missing from the files are listed in the report so an administrator can decide.
New staff accounts get no password; they set one through the account setup step (P2) or
`python manage.py changepassword <email>`.
"""

import csv
import json
import math
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.core.models import Category, Department
from apps.geo.models import Ward

ROLES = {r.value for r in User.Role} - {User.Role.CITIZEN.value}
HEX = set("0123456789abcdefABCDEF")


def ring_area_km2(ring):
    """Area of a [lng, lat] ring in km² (local equirectangular projection; accurate for a city)."""
    lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
    R = 6371.0088
    pts = [(math.radians(x) * R * math.cos(lat0), math.radians(y) * R) for x, y in ring]
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))) / 2


def geometry_area_km2(geom):
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    return sum(ring_area_km2(p[0]) - sum(ring_area_km2(h) for h in p[1:]) for p in polys)


class Report:
    def __init__(self):
        self.errors, self.warnings, self.lines = [], [], []

    def error(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg):
        self.warnings.append(f"{where}: {msg}")


class Command(BaseCommand):
    help = "Check and load wards, departments, categories and staff from the master data folder."

    def add_arguments(self, parser):
        default = getattr(settings, "MASTER_DATA_DIR", settings.BASE_DIR / "master_data")
        parser.add_argument("--dir", default=str(default))
        parser.add_argument("--commit", action="store_true", help="Apply the changes (default: report only)")
        parser.add_argument("--city-population", type=int, default=1869729,
                            help="Total used to estimate ward populations that are not in ward_population.csv "
                                 "(default: GVMC Census 2011 incl. Anakapalle and Bheemili, approx.)")

    # ------------------------------------------------------------------ reading
    def csv_rows(self, name, required):
        path = self.folder / name
        if not path.exists():
            return None
        with path.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            missing = [c for c in required if c not in (reader.fieldnames or [])]
            if missing:
                self.r.error(name, f"missing columns {', '.join(missing)}")
                return []
            rows = [(i, {k: (v or "").strip() for k, v in row.items() if k}) for i, row in enumerate(reader, start=2)]
            return [(i, row) for i, row in rows if any(row.values())]

    def handle(self, *args, **o):
        self.folder, self.r = Path(o["dir"]), Report()
        if not self.folder.is_dir():
            raise CommandError(f"Folder {self.folder} not found.")
        plan = {"departments": self.check_departments(), "wards": self.check_wards(o["city_population"])}
        plan["categories"] = self.check_categories(plan["departments"])
        plan["staff"] = self.check_staff(plan["departments"], plan["wards"])
        self.print_report(plan, o["commit"])
        if self.r.errors:
            raise CommandError(f"{len(self.r.errors)} problem(s) found; nothing was changed. "
                               "Fix the files and run again.")
        if o["commit"]:
            with transaction.atomic():
                counts = self.apply(plan)
            self.stdout.write(self.style.SUCCESS("Applied: " + ", ".join(f"{k} {v}" for k, v in counts.items())))
        else:
            self.stdout.write("Report only. Run again with --commit to apply.")

    # ------------------------------------------------------------------ checks
    def check_departments(self):
        rows = self.csv_rows("departments.csv", ["code", "name"])
        out = {d.code: {"name": d.name, "head": d.head_name, "exists": True} for d in Department.objects.all()}
        if rows is None:
            self.r.warn("departments.csv", "not found; existing departments kept")
            return {"rows": {}, "known": set(out)}
        new = {}
        for line, row in rows:
            code = row["code"].lower()
            if not code.replace("_", "").isalnum():
                self.r.error(f"departments.csv line {line}", f"code {row['code']!r} may only use letters, digits and _")
            elif code in new:
                self.r.error(f"departments.csv line {line}", f"duplicate code {code}")
            elif not row["name"]:
                self.r.error(f"departments.csv line {line}", "name is empty")
            else:
                new[code] = {"name": row["name"], "head": row.get("head", "")}
        return {"rows": new, "known": set(out) | set(new)}

    def check_categories(self, depts):
        rows = self.csv_rows("categories.csv", ["code", "name", "department", "severity", "sla_hours"])
        if rows is None:
            self.r.warn("categories.csv", "not found; existing categories kept")
            return {}
        new = {}
        for line, row in rows:
            where, code = f"categories.csv line {line}", row["code"].lower()
            try:
                severity, sla = float(row["severity"]), int(row["sla_hours"])
            except ValueError:
                self.r.error(where, "severity must be a number and sla_hours a whole number")
                continue
            if code in new:
                self.r.error(where, f"duplicate code {code}")
            elif row["department"].lower() not in depts["known"]:
                self.r.error(where, f"unknown department {row['department']!r}")
            elif not 0 <= severity <= 1:
                self.r.error(where, "severity must be between 0 and 1")
            elif not 1 <= sla <= 24 * 60:
                self.r.error(where, "sla_hours must be between 1 and 1440")
            else:
                color = row.get("color") or "#888888"
                if not (len(color) == 7 and color[0] == "#" and set(color[1:]) <= HEX):
                    self.r.warn(where, f"colour {color!r} is not #RRGGBB; grey used")
                    color = "#888888"
                safety = row.get("is_safety", "").lower() in ("1", "true", "yes", "y")
                new[code] = {"name": row["name"], "department_id": row["department"].lower(), "severity": severity,
                             "sla_hours": sla, "is_safety": safety, "color": color}
        return new

    def check_wards(self, city_population):
        path = self.folder / "wards.geojson"
        if not path.exists():
            self.r.warn("wards.geojson", "not found; existing wards kept")
            return {}
        try:
            features = json.loads(path.read_text(encoding="utf-8"))["features"]
        except (ValueError, KeyError) as exc:
            self.r.error("wards.geojson", f"not valid GeoJSON ({exc})")
            return {}
        wards = {}
        for i, f in enumerate(features, start=1):
            p, g = f.get("properties") or {}, f.get("geometry") or {}
            try:
                number = int(p.get("number"))
            except (TypeError, ValueError):
                self.r.error(f"wards.geojson feature {i}", "property 'number' missing or not a number")
                continue
            if number in wards:
                self.r.error(f"wards.geojson feature {i}", f"ward {number} appears twice")
                continue
            if g.get("type") not in ("Polygon", "MultiPolygon"):
                self.r.error(f"wards.geojson ward {number}", "geometry must be a Polygon or MultiPolygon")
                continue
            area = round(geometry_area_km2(g), 2)
            if area <= 0:
                self.r.error(f"wards.geojson ward {number}", "boundary has no area")
                continue
            wards[number] = {"zone": str(p.get("zone") or ""), "lgd_code": str(p.get("lgdCode") or ""), "boundary": g,
                             "area_km2": area, "name": f"Ward {number}", "population": None}
        names = self.csv_rows("ward_names.csv", ["ward_no", "locality"]) or []
        for line, row in names:
            n = int(row["ward_no"]) if row["ward_no"].isdigit() else None
            if n not in wards:
                self.r.error(f"ward_names.csv line {line}", f"ward {row['ward_no']!r} is not in wards.geojson")
            elif row["locality"]:
                wards[n]["name"] = row["locality"][:80]
        pops = self.csv_rows("ward_population.csv", ["ward_no", "population"]) or []
        for line, row in pops:
            n = int(row["ward_no"]) if row["ward_no"].isdigit() else None
            if n not in wards:
                self.r.error(f"ward_population.csv line {line}", f"ward {row['ward_no']!r} is not in wards.geojson")
            elif not row["population"].isdigit() or int(row["population"]) <= 0:
                self.r.error(f"ward_population.csv line {line}", "population must be a positive whole number")
            else:
                wards[n]["population"] = int(row["population"])
        missing = [n for n, w in wards.items() if w["population"] is None]
        if missing:
            known = sum(w["population"] for w in wards.values() if w["population"])
            share = max(1, round(max(0, city_population - known) / len(missing)))
            for n in missing:
                wards[n]["population"], wards[n]["estimated"] = share, True
            self.r.warn("ward_population.csv", f"{len(missing)} wards have no official population; each gets an "
                                               f"estimated equal share of {share:,} (marked as an estimate)")
        for w in wards.values():
            w.setdefault("estimated", False)
            w["density"] = round(w["population"] / w["area_km2"])
        return wards

    def check_staff(self, depts, wards):
        rows = self.csv_rows("staff.csv", ["name", "email", "role"])
        if rows is None:
            self.r.warn("staff.csv", "not found; no staff accounts changed")
            return {}
        ward_numbers = set(wards) | set(Ward.objects.values_list("number", flat=True))
        new = {}
        for line, row in rows:
            where, email = f"staff.csv line {line}", row["email"].lower()
            role, dept = row["role"].lower(), row.get("department", "").lower()
            nums = [x.strip() for x in row.get("wards", "").replace(",", ";").split(";") if x.strip()]
            if "@" not in email or "." not in email.split("@")[-1]:
                self.r.error(where, f"email {row['email']!r} is not valid")
            elif email in new:
                self.r.error(where, f"email {email} appears twice")
            elif role not in ROLES:
                self.r.error(where, f"role must be one of {', '.join(sorted(ROLES))}")
            elif role in ("field", "reviewer") and dept not in depts["known"]:
                self.r.error(where, f"{role} needs a known department (got {dept!r})")
            elif any(not x.isdigit() or int(x) not in ward_numbers for x in nums):
                self.r.error(where, f"unknown ward in {row.get('wards')!r}")
            elif not row["name"]:
                self.r.error(where, "name is empty")
            else:
                new[email] = {"full_name": row["name"], "phone": row.get("phone", ""), "role": role,
                              "department_id": dept if role in ("field", "reviewer") else None,
                              "wards": sorted(int(x) for x in nums)}
        return new

    # ------------------------------------------------------------------ report and apply
    def print_report(self, plan, commit):
        w = self.stdout.write
        w(f"Master data in {self.folder}")
        existing = {
            "departments": set(Department.objects.values_list("code", flat=True)),
            "categories": set(Category.objects.values_list("code", flat=True)),
            "wards": set(Ward.objects.values_list("number", flat=True)),
            "staff": set(User.objects.exclude(role=User.Role.CITIZEN).values_list("email", flat=True)),
        }
        sources = {"departments": plan["departments"]["rows"], "categories": plan["categories"], "wards": plan["wards"],
                   "staff": plan["staff"]}
        for key, rows in sources.items():
            if not rows:
                continue
            keys = set(rows)
            extra = existing[key] - keys
            w(f"  {key:<12} {len(keys)} in files: {len(keys - existing[key])} new, "
              f"{len(keys & existing[key])} to update"
              + (f"; {len(extra)} in the database but not in the files (left as they are)" if extra else ""))
        if plan["wards"]:
            named = sum(1 for x in plan["wards"].values() if not x["name"].startswith("Ward "))
            est = sum(1 for x in plan["wards"].values() if x["estimated"])
            w(f"  ward names   {named} of {len(plan['wards'])} have a locality name; {est} populations are estimates")
        for msg in self.r.warnings:
            w(self.style.WARNING(f"  note: {msg}"))
        for msg in self.r.errors:
            w(self.style.ERROR(f"  problem: {msg}"))

    def apply(self, plan):
        counts = {}
        for code, d in plan["departments"]["rows"].items():
            Department.objects.update_or_create(code=code, defaults={"name": d["name"], "head_name": d["head"]})
        counts["departments"] = len(plan["departments"]["rows"])
        for code, c in plan["categories"].items():
            Category.objects.update_or_create(code=code, defaults={**c, "is_active": True})
        counts["categories"] = len(plan["categories"])
        for n, w in plan["wards"].items():
            Ward.objects.update_or_create(number=n, defaults={
                "name": w["name"], "zone": w["zone"], "lgd_code": w["lgd_code"], "boundary": w["boundary"],
                "area_km2": w["area_km2"], "population": w["population"], "population_estimated": w["estimated"],
                "density": w["density"]})
        counts["wards"] = len(plan["wards"])
        created = 0
        coded = User.objects.filter(staff_code__regex=r"^U\d+$").values_list("staff_code", flat=True)
        codes = [int(c[1:]) for c in coded]
        for email, s in plan["staff"].items():
            user = User.objects.filter(email=email).first()
            if user is None:
                codes.append(max(codes, default=0) + 1)
                user = User.objects.create_user(email=email, password=None, full_name=s["full_name"], role=s["role"],
                                                phone=s["phone"], department_id=s["department_id"],
                                                staff_code=f"U{codes[-1]:03d}")
                user.set_unusable_password()
                created += 1
            else:
                for k in ("full_name", "role", "phone", "department_id"):
                    setattr(user, k, s[k])
            user.save()
            user.wards.set(s["wards"])
        counts["staff"] = f"{len(plan['staff'])} ({created} new, without a password yet)"
        return counts
