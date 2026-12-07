# Runbook: add a department or change wards

GVMC changes its structure from time to time: a new department, a category moved between departments, or new ward
boundaries. The next expected one is the move from 98 to 120 wards (state notification, September 2026). Everything
goes through the master-data files in `backend/master_data/` (columns explained in `backend/master_data/README.md`)
and one import command. The command **never deletes**: it adds and updates by key, and reports what is missing.

`$P` is the Compose shorthand from [README.md](README.md). On the server the files are in
`backend/master_data/`. Keep the real `staff.csv` on the server only, never in git.

## A. Add a department (about 15 minutes)

1. **`departments.csv`:** add a line `code,name,head`, for example `health,Public Health,Dr. K. Sunitha`. The code
   uses only letters, digits and `_`, and never changes later.
2. **`categories.csv`:** give the department its complaint types, for example
   `stray_dogs,Stray dogs,health,0.5,72,no,#59A14F` (severity 0–1, deadline in hours, safety yes/no, map colour).
   To **move** an existing category to the new department, change only its `department` column. Only new complaints
   go to the new department: open complaints stay where they are. Move those one by one with **Transfer** on the
   complaint page, or leave them to finish.
3. **Check the files** (changes nothing, lists every problem with its line number):
   ```bash
   docker compose $P exec backend python manage.py import_master_data
   ```
4. **Apply:** the same command with `--commit`.
5. **People:**
   - Add the department's reviewers and field staff in Users & Roles (department set). They get an emailed setup
     link.
   - The `head` column is only the name shown on screen. The person who **receives level-2 escalations** is set in
     the admin site: `/admin/` → Departments → the department → *Head user*. While it is empty, the department's
     reviewers get them.
6. **Check:**
   - The new categories appear on the citizen's report form.
   - On the staging site, a test complaint of the new category reaches the new department's reviewers.

## B. Change ward boundaries or add wards (about 30 minutes plus checking)

This changes where every complaint belongs, so do it outside office hours, with a backup.

1. **Prepare the files:**
   - `wards.geojson`: one feature per ward, properties `number`, `zone`, `lgdCode`, geometry Polygon or
     MultiPolygon, coordinates in longitude/latitude (WGS 84).
   - `ward_names.csv`: locality names.
   - `ward_population.csv`: official populations if published. Missing wards get an equal share and are marked
     "estimated" in the app.
2. **Check:** `docker compose $P exec backend python manage.py import_master_data`. Read the report:
   - Each ward's area should look sensible (GVMC wards are roughly 1–30 km²).
   - It lists wards that are in the database but not in the file. Those stay, because complaints point to them.
3. **Back up:** `docker compose $P exec backup backup-now`
4. **Apply:** `import_master_data --commit`. New complaints now get their ward from the new boundaries.
5. **Existing complaints** still carry their old ward number. If ward numbers were reused for different areas (as in
   98 → 120), that is wrong for maps, ward reports and fairness figures. See what would change:
   ```bash
   docker compose $P exec backend python manage.py reassign_wards            # report only
   ```
   Decide with the commissioner's office, because ward-wise history changes. Then:
   ```bash
   docker compose $P exec backend python manage.py reassign_wards --commit   # one transaction, written in the audit log
   ```
   The population and density saved with each old complaint stay as they were when it was reported.
6. **Officers:** each ward officer's wards are numbers. Check every officer in Users & Roles against GVMC's new
   ward allocation and correct it. A new complaint in a ward that has no officer gets no officer, so do this before
   office hours start.
7. **Recompute** hotspots, forecasts and the models for the new wards:
   ```bash
   docker compose $P exec backend python manage.py run_job hotspots
   docker compose $P exec backend python manage.py run_job forecasts
   docker compose $P exec backend python manage.py run_job ml
   ```
   New wards have no history yet, so their forecasts are low-confidence for the first few months.
8. **Tell people:** officers and the commissioner's office. Reports that compare with last year are now comparing
   different areas for some ward numbers.

## Retiring something

Departments, wards and categories are never deleted, because old complaints refer to them.
- **A category:** switch it off in the admin site (`/admin/` → Categories → untick *Active*). It disappears from the
  report form; its complaints stay.
- **A department:** move its categories to another department (section A, step 2) and set its staff inactive or
  move them.
- **A ward:** a ward that no longer exists stays in the database with its old complaints. Section B, step 5 moves
  those complaints to the wards that now cover their locations.
