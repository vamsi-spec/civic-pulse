# REST API

Base address: `/api/`. Interactive documentation: `/api/docs/` (Swagger UI). Schema: `/api/schema/`.
Every endpoint in one table: [generated/api-endpoints.md](generated/api-endpoints.md) (run `export_docs`).

## Conventions

| Topic | Rule |
|---|---|
| Format | JSON in and out; complaint submission and evidence upload use `multipart/form-data` for photos. |
| Sign in | `POST /api/auth/login/` with `{email, password}` returns `{access, refresh}`. Send `Authorization: Bearer <access>`. The access token lasts 60 minutes; `POST /api/auth/refresh/` with `{refresh}` gives a new one (refresh lasts 7 days). |
| Lists | `?page=2&page_size=100` (up to 10,000). Answer: `{count, next, previous, results}`. |
| Filters | Complaints: `ward`, `category`, `department`, `priority`, `status` (`open`, `closed` or an exact status), `overdue`, `safety`, `created_from`, `created_to`, `assigned_to_me`; `ordering=-priority_score` etc. |
| Errors | `{"detail": "…"}` or field errors `{"field": ["…"]}`; 400 invalid, 401 not signed in, 403 role not allowed, 404 not found, 429 too many requests. |
| Shapes | Responses use the same JSON shapes as the demo data files, so the frontend works the same in demo and live mode. |
| Time | ISO 8601 with time zone. With the demo clock on, "now" starts at 7 Nov 2026 12:30 UTC when the data is seeded. |

## Who may call what

Administrators pass every role check. "Staff" means every role except citizen.

| Area | Endpoint (main ones) | Citizen | Officer | Field | Reviewer | Commissioner | Admin |
|---|---|---|---|---|---|---|---|
| Reference | `GET categories/ departments/ wards/ wards/geojson/ weather/ meta/ config/` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ (and edit) |
| Complaints | `POST complaints/` (submit) | ✓ | ✓ (walk-in) | | | | ✓ |
| | `GET complaints/`, `complaints/{code}/`, `complaints/points/` | own only | ✓ | ✓ | ✓ | ✓ | ✓ |
| | `GET complaints/mine/` | own complaints | | own jobs | | | |
| | `POST complaints/{code}/assign/` | | ✓ | | | | ✓ |
| | `POST complaints/{code}/status/` | | ✓ | own jobs | own department | | ✓ |
| | `POST complaints/{code}/escalate/` | | ✓ | | ✓ | ✓ | ✓ |
| Evidence | `POST evidence/` | | | own jobs | | | ✓ |
| | `GET evidence/`, `POST evidence/{code}/decision/` | | view | view | ✓ (own department) | view | ✓ |
| Intelligence | `GET alerts/ duplicates/ hotspots/ recurrences/` | | ✓ | ✓ | ✓ | ✓ | ✓ |
| | `POST alerts/{code}/action/` | | ✓ | | ✓ | ✓ | ✓ |
| | `POST duplicates/{code}/review/`, `recurrences/{code}/review/` | | ✓ | | ✓ | | ✓ |
| | `POST intelligence/run/{job}/` | | | | | | ✓ |
| Analytics | `GET analytics/kpis/ trend/ by-*/ actions/ relationships/ equity/` | | ✓ | ✓ | ✓ | ✓ | ✓ |
| Forecasts and ML | `GET forecasts/ …`, `GET complaints/{code}/sla-risk/`, `GET ml/evaluation/` | | ✓ | ✓ | ✓ | ✓ | ✓ |
| | `POST ml/classify/` (category suggestion) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Planning | `POST simulation/run/` | | ✓ | | | ✓ | ✓ |
| Administration | `GET/POST users/`, `PATCH users/{id}/` | | view | view | view | view | ✓ |
| | `PUT categories/`, `PUT config/`, `GET audit/` | | | | | | ✓ |
| | `POST imports/`, `POST imports/{id}/commit/`, `POST dataset/export/`, `POST demo/reset/` | | | | | | ✓ |
| Dataset | `GET dataset/manifest/ dataset/dictionary/` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ (public) |

Further rules inside the endpoints: a job can be assigned only to field staff of the complaint's department; evidence
can be added only to a job that is In Progress or Reopened; a batch can be imported once; an admin cannot
deactivate their own account.

## Example

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login/ -H "Content-Type: application/json" \
  -d '{"email":"demo.officer@civicpulse.in","password":"Demo@1234"}' | python -c "import sys,json;print(json.load(sys.stdin)['access'])")
curl -s "localhost:8000/api/complaints/?status=open&safety=true&ordering=-priority_score&page_size=5" \
  -H "Authorization: Bearer $TOKEN"
```
