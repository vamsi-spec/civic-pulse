# Backend design and implementation

_Chapter draft for the project report. Figures are in `docs/diagrams/` (PNG). Numbers marked **[fill in]** come from
commands you run on your laptop (section 8 says which)._

## 1. Purpose of the backend

The first version of CivicPulse was a React website running on a synthetic dataset stored as JSON files. It showed
every screen, but nothing was saved, no one signed in, and every "intelligent" number had been written by the data
generator. The backend replaces that with a working system:

* real sign-in for six roles, with every rule enforced on the server;
* a complaint workflow from submission to verified closure, recorded in a timeline and an audit log;
* the analysis methods (hotspots, duplicate detection, priority, repeat complaints, forecasting, simulation,
  fairness) computed from the database and measured against the dataset's ground truth;
* scheduled jobs that keep the analysis current without anyone pressing a button;
* a production setup that runs the whole system on one server with HTTPS.

The website was not rewritten. Its service layer was given a second mode (live) in which the same functions call
the API, and the API was designed to return exactly the JSON shapes of the demo files.

## 2. Architecture

**Figure: System architecture (`architecture.png`).**

The backend has three layers.

1. **API layer (Django 5.2 + Django REST Framework).** Ten Django apps, one per area: accounts, core, geo,
   complaints, intelligence, analytics, forecasting, simulation, ingestion and dataset. Views check permissions,
   validate input and call services; they contain no algorithms.
2. **Service layer.** Functions such as `create_complaint`, `change_status`, `assign`, `upload_evidence` and the job
   functions own the business rules: allowed status changes, who may make them, which side effects follow (timeline
   entry, alert, audit record, duplicate check). Every write happens inside a database transaction.
3. **Analytics engine.** Thirteen pure-Python modules with no Django imports (`analytics_engine/`). They take plain
   lists and dictionaries and return plain results, so each method is tested directly against the synthetic ground
   truth and can be reused in a notebook.

Background work runs on **Celery** with **Redis** as the queue (production phase P6; the first version used
APScheduler). A **beat** container puts nine scheduled jobs on the queue: the overdue scan and the escalation ladder
(every 15 minutes), the SMS/email outbox (every minute), the priority re-rank (hourly), hotspot detection (nightly),
the staff digest (daily), forecast and model training (weekly) and the commissioner's report (monthly). **Worker**
containers run them with retries and a lock per job, and also send each SMS or email seconds after it is queued. **PostgreSQL 16 with PostGIS** stores all records, with indexed geometry for wards and complaints (phase P6). Photos are kept in a private **MinIO** bucket and shown through signed links that expire after an hour; trained models and dataset exports live in a media volume.

Technology choices and the reasons for them:

| Choice | Alternative considered | Reason |
|---|---|---|
| Django + DRF | Flask, FastAPI | Built-in admin, ORM with migrations, authentication and permissions; less code for a CRUD-heavy system. |
| PostgreSQL | MySQL, SQLite | Reliable concurrent writes, JSON columns for model metrics and forecasts, a path to PostGIS. |
| PostGIS (computed columns) + Shapely fallback | GeoDjango | Started with Shapely only; phase P6 added PostGIS for indexed ward lookup and nearby searches without changing the models or adding GDAL to the image. |
| JWT (SimpleJWT) | Sessions | Stateless; the same tokens work for a future mobile app. |
| Celery + Redis | APScheduler | Started with APScheduler; moved to Celery in phase P6 for retries, job locks, several workers and a shared cache. |
| Docker Compose | Manual installation | Identical setup on every team member's laptop and on the server. |

## 3. Data model

**Figure: ER diagram (`er-overview.png`). Figure: complaint life cycle (`complaint-states.png`).**

The central table is **Complaint**. It stores where (latitude, longitude, ward), what (category, description,
photo), when (created, due, resolved, closed), who (citizen, ward officer, assigned field staff), the current status,
and the derived signals: priority score with its five components, safety and overdue flags, links to duplicates and
repeats, and the weather on the day it was reported. Every status change adds a row to **StatusEvent**, and every
action by any user adds a row to **AuditLog**, so the history of a complaint can always be reconstructed.

The analysis results are stored as tables of their own: **Alert**, **DuplicateCandidate**, **RecurrenceLink**,
**HotspotRun/Hotspot**, **ModelVersion** and **ForecastRun**. This keeps every result reviewable: an officer can
confirm or reject a duplicate pair or a repeat link, and the decision is recorded.

The status workflow is a state machine with seven states. Allowed changes are listed in one place in the code
(`TRANSITIONS`), and each role may set only some target states (for example field staff only In Progress and
Resolved, and only on their own jobs). A complaint can be closed only by a reviewer approving repair evidence.

## 4. API and security

The API has about 60 endpoints, documented automatically from the code with drf-spectacular (Swagger UI at
`/api/docs/`, full list in `docs/generated/api-endpoints.md`). Lists are paginated and filterable; errors are returned
as readable messages that the website shows directly.

Security measures:

* passwords hashed by Django; sign-in limited to 20 attempts per minute, submissions to 30 per hour;
* a role check on every endpoint, plus object rules inside the services (own jobs, own department, own complaints);
* every change written to the audit log with the user, role and IP address;
* uploaded photos validated, resized and re-encoded, with location metadata removed from the stored file;
* in production: debug off, mandatory secret key and host list, HTTPS with secure cookies and HSTS, and a database
  that is not reachable from outside the server.

## 5. Main workflows

**Figures: `seq-submit.png`, `seq-verification.png`, `seq-forecast-job.png`, `seq-import.png`.**

*Submission.* The server finds the ward from the coordinates (point in polygon), sets the deadline from the
category, checks safety keywords (English and Telugu written in English letters), computes the priority, stores the
weather of the day, assigns the ward officer, raises a safety alert when needed and records the event. It then looks
for possible duplicates and repeats. These checks run after the complaint is saved, so a failure in them can never
lose a citizen's complaint.

*Repair verification.* Field staff upload before and after photos. The server reads the camera time and GPS from the
photos, checks the time order and the distance from the complaint, and moves the complaint to Resolved. A reviewer
from the same department approves (Closed), rejects (Reopened) or asks for more evidence (back to In Progress).

*Forecasting.* Every week the worker builds weekly counts per ward and category, trains the candidate models on a
chronological split, keeps the best model for each horizon and stores the forecasts with the full comparison.

*Data import.* An administrator uploads a CSV file; the server validates every row with the same rules as the
website, stores the report and creates complaints from the valid rows only after the administrator confirms.

## 6. Algorithms and results

All results were measured on the synthetic dataset (4,150 complaints placed in the 98 real GVMC wards, 10 categories, one year), whose
generator plants known hotspots, duplicates and repeats. Full tables: `CivicPulse_Algorithm_Results.md`; re-run with
`python manage.py evaluate_models`.

**[Update this table after the switch to the real 98 GVMC wards: run `python manage.py evaluate_models` and copy the new figures. The values below were measured on the earlier 25-ward data.]**

| Module | Method | Result |
|---|---|---|
| Priority | Weighted sum of severity, overdue time, recurrence, population density and number of reports | Reproduces every demo score and band exactly; every score is explained by its components. |
| Hotspots | DBSCAN with haversine distance, per category, 150 m / 5 points, last 180 days | 12 of 12 planted hotspots found (a 250 m grid finds 10); silhouette 0.94. |
| Duplicates | 0.4 × distance + 0.3 × time + 0.3 × TF-IDF text similarity, threshold 0.40 | Precision 0.86, recall 0.97, F1 0.91. |
| Repeat complaints | Same category within 100 m and 90 days after closure, ignoring current hotspots | Precision 0.56, recall 0.79 (the rule alone: 0.11 / 0.88). |
| Forecasting | Lag and rolling features; naive, 4-week mean, Random Forest, XGBoost | 4-week mean best at 7 days (MAE 0.270); ML best at 14 days (≈4% better) and 30 days (≈11% better). |
| Category suggestion | TF-IDF (words + character pieces) + logistic regression + domain word list | 0.995 accuracy on unseen templates; 0.93 on 60 hand-written English and Telugu-English texts. |
| Deadline risk | Random Forest on submission-time features, SHAP/occlusion reasons | ROC-AUC 0.52: no learnable signal in the synthetic data (ceiling ≈ 0.55); shown as a prototype. |
| Crew simulator | Six policies; 0/1 knapsack solved as an integer linear programme (PuLP + CBC) | Same results as the browser version (parity test); the ILP finishes the most jobs with the shortest waits. |
| Issue relationships | Association rules on 14-day ward windows with lagged lift | Drain blockage → waterlogging found (lift 1.75, delay 1 week). |
| Service fairness | Complaints per 1,000 people, Gini, Lorenz curve, blind-spot rules | Gini 0.223 for complaint rates; 4 possible blind-spot wards. |

Three findings changed the design. The duplicate detector originally required a minimum text similarity; this cut
recall to about 0.6, because people describe the same problem in different words, so a combined score threshold is
used instead. The repeat-complaint rule flagged hundreds of false repeats inside chronic problem areas, so reports
inside current hotspots are left to the hotspot module. And the first classifier result of 100% turned out to be
template memorisation in the synthetic text, so it is now tested on unseen templates and on hand-written sentences.
The deadline-risk model is reported honestly as not predictive on this data; its pipeline is ready for real data.

## 7. Testing

Tests use pytest with pytest-django against a real PostgreSQL database in Docker.

| Kind | Files | What is checked |
|---|---|---|
| Engine unit tests | `test_engine`, `test_recurrence_engine`, `test_forecasting_engine`, `test_ml_engine`, `test_planning_engine` | Each algorithm on small inputs with planted patterns (for example DBSCAN finds planted clusters and ignores scatter, association rules find a planted pair and its delay, the ILP equals exact dynamic programming on 20 random cases, the simulator matches the JavaScript version, priority matches the generator). Full-dataset measurements against the ground truth come from `evaluate_models`. |
| API tests | `test_complaints`, `test_field_review`, `test_intelligence`, `test_analytics`, `test_forecasting`, `test_ml`, `test_planning`, `test_admin_tools`, `test_reference` | Every endpoint's answer shape and its side effects (timeline, alerts, audit log). |
| Permission tests | `test_permissions`, `test_auth`, and checks in every API test | Each role allowed and refused where it should be; login throttling; token refresh. |
| Workflow test | `test_complaints::test_full_workflow`, `test_field_review` | Submit → assign → start → resolve → close by the officer, field staff and reviewer; photo evidence and the reviewer's decision. |
| Data tests | `test_seed`, `test_models` | The seeded database matches the demo files (counts, codes, priorities, links). |
| Deployment and performance | `test_deploy`, `test_performance` | Production settings refuse unsafe values; the load-test command and the map endpoint work. |

In total there are about 120 test functions. Coverage of `analytics_engine`: **[fill in from
`pytest --cov=analytics_engine`]**% (target ≥ 70%); whole backend: **[fill in]**%.

## 8. Performance

The `load_test` command copies the seeded complaints into 50,000 extra test complaints spread over a year, times
each main endpoint five times after a warm-up and records the median, the slowest time and the number of database
queries.

**[Paste the table from `backend/media/perf/load_test_54150.md` here.]**

Measures that keep the endpoints fast: indexes on the columns used for filtering (ward + status, category + created
time, department + status, status, priority, safety, overdue, due time); `select_related` so a page of complaints
costs a fixed number of queries; aggregates computed in the database (`COUNT … FILTER`) instead of in Python; a
compact `points` endpoint for the map that returns only coordinates and labels; and cached results for the
association-rule analysis.

## 9. Deployment

**Figure: deployment (`deployment.png`).**

One command (`docker compose -f docker-compose.prod.yml up -d --build`) starts PostgreSQL, Gunicorn with the
Django API, the worker, and Nginx. Nginx serves the React build and the uploaded files, forwards `/api/` and
`/admin/` to Gunicorn, and terminates HTTPS with a free Let's Encrypt certificate. The website is built in live mode
and uses the API on the same address, so no cross-origin setup is needed. Backups are a single `pg_dump`.

## 10. Limitations and future work

* **Synthetic data.** All results come from generated data with planted patterns; they show that the methods work
  as designed, not how well they work on a real city. The import pipeline is ready for real grievance exports
  (for example from GVMC or open 311 datasets).
* **Deadline risk** cannot be learned from this data; it needs real resolution times.
* **SMS** is built (phase P4) but sends only after DLT registration of the sender and templates; until then it is logged.
* **Scale.** Jobs run on Celery workers that can be added as load grows; ward lookup and nearby searches use PostGIS
  indexes; lists, maps and dashboards are paged, clustered and cached (phase P6).
* A few analysis pages (wards and departments, simulator, repeat complaints, priority queue) still load up to
  10,000 complaints at once; the complaint list, map and field jobs page through the server (phase P6).
