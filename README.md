# CivicPulse

Municipal Grievance Intelligence & Preventive Decision-Support System
Final Year Project, B.Tech CSE (2023–27), ANITS Visakhapatnam. Guide: Mrs. Y. Padma Sri.

```
civic-pulse/
├── civicpulse-frontend/   React demo website (works on its own with demo data)
├── backend/               Django REST API + PostgreSQL (being built in phases B0–B8)
├── docker-compose.yml     database + backend (+ optional frontend container)
└── .env.example           settings template, copy to .env
```

## Run the backend

Needs Docker Desktop (running).

```bash
copy .env.example .env          # Windows  (macOS/Linux: cp .env.example .env)
docker compose up --build
```

* API health check: http://localhost:8000/api/health/
* API documentation: http://localhost:8000/api/docs/
* Django admin: http://localhost:8000/admin/ (create an account first, see below)

Useful commands (in a second terminal):

```bash
docker compose exec backend python manage.py createsuperuser
docker compose exec backend pytest
docker compose exec backend ruff check .
docker compose down            # stop (data is kept)
docker compose down -v         # stop and delete the database
```

## Load the demo data (phase B1)

```
docker compose exec backend python manage.py makemigrations
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py seed_demo
```

`seed_demo --reset` wipes the demo data and loads it again (your own superuser is kept).
Demo logins: `demo.citizen@civicpulse.in`, `demo.officer@…`, `demo.field@…`, `demo.reviewer@…`,
`demo.commissioner@…`, `demo.admin@…` – password `Demo@1234`. The demo admin can also sign in at `/admin/`.

## Jobs and algorithms (phase B4)

The `worker` container keeps alerts, priorities and hotspots up to date on a schedule. To run a job now:

```
docker compose exec backend python manage.py run_job all          # overdue + priority + hotspots
docker compose exec backend python manage.py evaluate_models       # numbers for the report
```

Admins can also call `POST /api/intelligence/run/<overdue|priority|hotspots>/`.

## Run the frontend

```
cd civicpulse-frontend
npm run dev        # demo mode: JSON files only, no backend needed
npm run dev:live   # live mode: real login and data through the API (backend must be running)
```

`dev:live` points the app at http://localhost:8000 and pre-fills the demo password. Screens move from demo JSON to the API phase by phase:
B2 = login + categories, departments, wards, weather, config, meta.

## Build phases

See `civicpulse-frontend/docs/` and the project plan: B0 Setup → B1 Database → B2 Login → B3 Complaints → B4 Analytics → B5 Field & review → B6 Forecasting/ML → B7 Planning & admin → B8 Quality & deploy.

## Tests, coverage and performance (phase B8)

```bash
docker compose exec backend pytest                                        # all tests
docker compose exec backend pytest --cov --cov-report=term                # coverage per file
docker compose exec backend pytest --cov=analytics_engine --cov-report=html   # report in backend/htmlcov/
docker compose exec backend python manage.py load_test                    # 50,000 extra complaints, timings
```

`load_test` copies the seeded complaints into 50,000 test complaints (codes `LT-…`), times the list, map, KPI and
chart endpoints, writes the table to `backend/media/perf/load_test_<count>.md` and removes the test complaints again
(`--keep` leaves them, `--cleanup` removes them later).

## Production

`docker-compose.prod.yml` runs Gunicorn + Nginx with the React app built in live mode, on one address with HTTPS.
Step-by-step guide: [deploy/README.md](deploy/README.md).

## Documentation

Architecture, data model, API, sequence diagrams, the backend report chapter and the live demo script:
[docs/README.md](docs/README.md). Regenerate the API reference and full ER diagram with
`docker compose exec backend python manage.py export_docs`.

## Demo and production modes

| | Demo (`APP_MODE=demo`, the default for development) | Production (`APP_MODE=production`) |
|---|---|---|
| Data | Synthetic, loaded by `seed_demo` | Real; master data from `backend/master_data/` via `import_master_data` |
| Clock | Demo clock starting 7 Nov 2026 | Real time |
| Accounts | Demo accounts with a shared password | Personal accounts; new staff get a one-time password |
| Demo tools | Reset demo, role switcher, demo badges, `load_test` | Switched off (they refuse to run) |
| Website build | `npm run dev`, `npm run dev:live` | `npm run build:prod` (no demo data files in the build) |

A production server can run a separate demo stack next to it: see [deploy/README.md](deploy/README.md).
