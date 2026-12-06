# Architecture

![System architecture](diagrams/architecture.png)

## Layers

| Layer | Technology | Responsibility |
|---|---|---|
| Presentation | React 18, Vite, Tailwind CSS, Leaflet, Recharts | One web app with role-based pages for six roles. A service layer switches between demo JSON files (offline demo) and the live REST API (`VITE_DATA_MODE=live`) without changing any page. |
| Application | Django 5.2, Django REST Framework, SimpleJWT, drf-spectacular | REST API, authentication, role rules, the complaint workflow, audit log, file uploads, scheduled jobs. |
| Analytics engine | Python, NumPy, pandas, scikit-learn, XGBoost, Shapely, PuLP | Every algorithm as plain functions with no Django imports, so each one is unit-tested directly on the synthetic ground truth and can be reused in notebooks. |
| Data | PostgreSQL 16 + PostGIS, MinIO (S3-compatible), media volume | Relational data with indexed ward shapes and complaint points; photos in a private bucket behind expiring signed links (phase P6); trained models and dataset exports as files. |
| Worker | Celery worker + beat, Redis queue (production phase P6; APScheduler before) | Jobs that run on a timetable or after a request (SMS, email), with retries and locks. |
| Cache | Redis (shared by all processes) | Rate limits, cached dashboards and job locks seen by every Gunicorn process. |

## Django apps

| App | Main models | Main endpoints |
|---|---|---|
| `accounts` | User (6 roles, department, wards) | `/api/auth/login/`, `/refresh/`, `/me/`, `/api/users/` |
| `core` | Department, Category, SystemConfig, AuditLog | `/api/categories/`, `/api/config/`, `/api/audit/`, `/api/demo/reset/` |
| `geo` | Ward (GeoJSON boundary, population, indicators), WeatherDay | `/api/wards/`, `/api/wards/geojson/`, `/api/weather/` |
| `complaints` | Complaint, StatusEvent, Evidence, IssueGroup | `/api/complaints/…`, `/api/evidence/…` |
| `intelligence` | Alert, DuplicateCandidate, RecurrenceLink, HotspotRun, Hotspot | `/api/alerts/`, `/api/duplicates/`, `/api/hotspots/`, `/api/recurrences/` |
| `analytics` | – (computed from complaints) | `/api/analytics/kpis/`, `/trend/`, `/by-ward/`, `/actions/`, `/relationships/`, `/equity/` |
| `forecasting` | ModelVersion, ForecastRun | `/api/forecasts/`, `/api/ml/classify/`, `/api/complaints/{code}/sla-risk/` |
| `simulation` | – | `/api/simulation/run/`, `/api/simulation/policies/` |
| `ingestion` | ImportBatch, ImportRow | `/api/imports/`, `/api/imports/{id}/commit/` |
| `dataset` | – (files) | `/api/dataset/manifest/`, `/api/dataset/export/` |

## Analytics engine modules

| Module | Method | Used for |
|---|---|---|
| `geo` | Point-in-polygon (Shapely prepared polygons), haversine distance | Ward of a complaint and distances when the database has no PostGIS (imports, unit tests); otherwise `apps/geo/spatial.py` asks PostGIS |
| `priority` | Weighted sum of five components (severity, overdue, recurrence, population density, reports) | Explainable 0–100 priority and band |
| `safety` | Keyword rules (English and Telugu written in English letters) | Safety alert on submission |
| `hotspots` | DBSCAN per category, haversine, 150 m / 5 points; 250 m grid as baseline | Hotspot map, cluster alerts |
| `duplicates` | 0.4 distance + 0.3 time + 0.3 TF-IDF cosine | Duplicate review queue |
| `recurrence` | Same category ≤ 100 m within 90 days of closure, outside current hotspots | Repeat-complaint tracking |
| `forecasting` | Lag and rolling features; naive, rolling mean, Random Forest, XGBoost; best per horizon | 7/14/30-day ward forecasts |
| `classifier` | TF-IDF (words + characters) + logistic regression + domain word list | Category suggestion while reporting |
| `sla_risk` | Random Forest / XGBoost on submission-time features, SHAP or occlusion reasons | Deadline-risk card (prototype) |
| `simulator` | Discrete-day simulation of six crew policies; 0/1 knapsack as ILP (PuLP + CBC) | Resource planning |
| `relationships` | Association rules on 14-day ward windows, lagged lift | Issue relationships |
| `equity` | Rates per 1,000 people, Gini, Lorenz curve, blind-spot rules | Service fairness |
| `actions` | Rules over hotspots, forecasts, overdue and safety signals | Recommended actions with reasons |

## Scheduled jobs (worker container)

| Job | When | What it does |
|---|---|---|
| Overdue scan | every 15 minutes | Marks complaints past their deadline, raises Overdue alerts |
| Priority re-rank | hourly | Recomputes every open complaint's priority (waiting time changes it) |
| Hotspots | daily 02:00 | New DBSCAN run on the last 180 days, cluster alerts |
| Forecasts | Monday 03:00 | Retrains and compares forecast models, stores the new forecast |
| ML models | Monday 03:30 | Retrains the category classifier and the deadline-risk model |

Any job can also be started by hand: `python manage.py run_job <overdue|priority|hotspots|forecasts|ml|all>`
or from the Admin screens (`POST /api/intelligence/run/{name}/`).

## Deployment

![Deployment](diagrams/deployment.png)

Development uses `docker-compose.yml` (Django `runserver`, code mounted, Vite dev server on the laptop).
Production uses `docker-compose.prod.yml`: Gunicorn behind Nginx, the React app built in live mode and served from
the same address, HTTPS from Let's Encrypt. Step-by-step guide: [deploy/README.md](../deploy/README.md).

## Design decisions

| Decision | Reason |
|---|---|
| Algorithms in a separate pure-Python package | Testable without a database, reusable in notebooks, and the web layer stays thin. |
| One JSON shape for demo files and API responses | The frontend was built and reviewed first on demo data; switching to live mode changed only the service layer. |
| PostGIS through computed columns, not GeoDjango | Phase P6: `geom` columns are GENERATED from the existing GeoJSON and lat/lng with GiST indexes, so ward lookup and nearby searches use the index while the models, API and backend image (no GDAL) stay unchanged; without PostGIS the Shapely path still works. |
| Celery + Redis (since phase P6; APScheduler until then) | Nine jobs plus per-message SMS/email delivery need retries, locks and more than one worker; Redis also gives one cache for all Gunicorn processes. Without `REDIS_URL` the app falls back to in-process execution. |
| JWT (access 60 min, refresh 7 days) | Works for the web app and for a future mobile app; no server sessions for the API. |
| Demo clock | The synthetic data ends on 7 Nov 2026; the server clock starts there when the data is seeded, so ages, deadlines and "overdue" stay meaningful in every demo. `DEMO_CLOCK=0` switches to real time. |

## Security

* Passwords hashed by Django (PBKDF2); login rate-limited (20/min); complaint submission rate-limited (30/hour).
* Every endpoint checks the role on the server; the frontend hiding a button is never the only protection.
* Citizens list only their own complaints; field staff can change only jobs assigned to them; reviewers decide only
  for their own department; a job can be assigned only to staff of the complaint's department. Ward officers can
  currently see and act on every ward (their own wards are the default filter in the app), which is listed as
  future work.
* Every change (status, assignment, review, settings, users, imports) is written to the audit log with user and IP.
* Uploaded photos are checked, rotated, resized and re-saved as JPEG with Pillow; camera time and GPS are read for
  the evidence checks, then dropped from the stored file.
* Production: `DEBUG` off, secret key and allowed hosts required, secure cookies and HSTS over HTTPS, the database
  has no public port.
