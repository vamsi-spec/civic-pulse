# City master data

Edit these files, then load them:

```
docker compose exec backend python manage.py import_master_data            # check only: prints a report
docker compose exec backend python manage.py import_master_data --commit   # apply
```

| File | Columns | Notes |
|---|---|---|
| `wards.geojson` | properties `number`, `zone`, `lgdCode` | The 98 GVMC wards (2024 map, OpenCity.in / Esri India Living Atlas, public domain). Replace with the official 120-ward file when GVMC publishes it. |
| `ward_names.csv` | `ward_no,locality` | Type the locality name of each ward (e.g. `33,One Town`). Empty = shown as "Ward 33". |
| `ward_population.csv` | `ward_no,population,source` | Official ward populations when available (GVMC electoral rolls, Census 2027). Wards not listed get an equal share of the city total and are marked **estimated** in the app. |
| `departments.csv` | `code,name,head` | `code`: short id, letters/digits/underscore (e.g. `roads`). |
| `categories.csv` | `code,name,department,severity,sla_hours,is_safety,color` | `severity` 0–1 (used by the priority score), `sla_hours` 1–1440, `is_safety` yes/no (raises an alert at once), `color` #RRGGBB. |
| `staff.csv` (copy `staff.example.csv`) | `name,email,phone,role,department,wards` | `role`: officer, field, reviewer, commissioner, admin. Field staff and reviewers need a department. `wards`: numbers separated by `;` (officers). New accounts have no password: they set one through account setup (phase P2) or an admin runs `python manage.py changepassword <email>`. |

Rules: records are added or updated by their key (ward number, code, email); nothing is ever deleted. If any row has
a problem, nothing is changed and the report lists every problem with its line number.

Never put real staff or citizen data in a public repository: keep the filled-in `staff.csv` on the server only.
