# CivicPulse – Frontend Modules (Demo Prototype)

**Project:** CivicPulse – Municipal Grievance Intelligence & Preventive Decision-Support System
**Team:** B.Tech CSE 2023–27, ANITS · **Guide:** Mrs. Y. Padma Sri
**Stack:** React 18, Vite, Tailwind CSS, React Router, React-Leaflet (OpenStreetMap/CARTO tiles), Recharts

All data shown is synthetic, generated for Visakhapatnam (all 98 real GVMC wards, 4,150 complaints over 12 months; category mix calibrated against real BBMP Bengaluru grievance data — see DATASET.md) and labelled "Illustrative / Demo Data" on every screen.

## 1. Architecture of the frontend

```
Pages (22 screens, role-based)  →  Services layer (src/services)  →  Demo JSON (public/data)
                                                     ↘ later: Django REST API
```

* **Role-based access:** six roles (Citizen, Ward Officer, Field Staff, Reviewer, Commissioner, Administrator); each role sees its own menu and is blocked from other pages.
* **Services layer:** pages never read data files directly. Replacing the demo services with API calls connects the real backend without changing the pages.
* **Demo state:** actions (new complaints, assignments, reviews, settings) are kept in session storage and recorded in the audit log; "Reset demo data" restores the original state.

## 2. Screens by role

| # | Screen | Roles | Key features |
|---|---|---|---|
| 1 | Landing page | Public | Problem, Collect→Analyze→Predict→Recommend, features, team |
| 2 | Login | Public | One-click demo roles |
| 3 | Role home | All | Live 30-day snapshot, tool shortcuts |
| 4 | Report complaint | Citizen | 4-step form, photo upload with compression, map pin, automatic ward detection (point-in-polygon), safety warning |
| 5 | My complaints | Citizen | Progress tracker per complaint |
| 6 | Track complaint | Citizen | Lookup by ID, status timeline |
| 7 | Dashboard | Officer, Commissioner, Admin | 5 KPIs, ward density map + hotspots, ward risk panel with forecast, recommended actions, category donut, 12-month trend |
| 8 | Complaint map | Officer, Commissioner, Field | All complaints as points, ward density and hotspot layers, filters, detail side panel |
| 9 | Complaints list | Officer, Reviewer | Status tabs, search, filters, sorting, pagination, CSV export |
| 10 | Complaint detail | All staff | Photo, location map, timeline, "Why this priority?" breakdown, SLA status, related/duplicate/repeat reports, repair evidence, assign / update status / escalate |
| 11 | Hotspots | Officer, Commissioner | DBSCAN clusters vs 250 m grid baseline, cluster drill-down |
| 12 | Duplicate review | Officer, Reviewer | Side-by-side pairs, confirm/reject, live precision/recall vs threshold |
| 13 | Priority queue | Officer | Adjustable weights with live re-ranking, rank-movement arrows, Spearman stability, safety pinned on top |
| 14 | Alerts | Officer, Reviewer | Safety / overdue / hotspot-backlog alerts, acknowledge / escalate / resolve |
| 15 | Wards & departments | Officer, Commissioner | Department backlog, resolution time vs SLA, sortable ward table, CSV export |
| 16 | Predictions | Commissioner | 7/14/30-day ward risk map, forecast vs actual with rainfall, model comparison (MAE/RMSE) |
| 17 | Repeat complaints | Officer, Commissioner | 7/30/90-day windows, candidate links with review, repair effectiveness by department |
| 18 | Resource simulator | Commissioner | Day-by-day simulation of 6 policies incl. 0/1-knapsack (ILP) optimisation, labelled SIMULATED |
| 19 | Issue relationships | Commissioner | Association-rule graph (support, confidence, lift, lag) |
| 20 | Service fairness | Commissioner | Ward choropleth, Gini coefficients, Lorenz curve, blind-spot flags with sources |
| 21 | My jobs | Field staff | Job list + map, directions, start work, before/after photos with time and GPS |
| 22 | Verification queue | Reviewer | Before/after comparison, location/time/metadata checks, approve / request evidence / reopen |
| 23 | Users & roles | Admin | Add/edit/deactivate users |
| 24 | Categories & SLAs | Admin | Severity, deadlines, safety routing |
| 25 | Weights & thresholds | Admin | Priority weights, DBSCAN, duplicate and recurrence parameters |
| 26 | Data import | Admin | CSV upload, row-by-row validation, data-quality report, template |
| 27 | Audit log | Admin | Searchable, filterable, exportable event history |

## 3. Responsible-design features visible in the UI

* Every data view carries a "Demo data" label; simulator results carry a "SIMULATED" banner.
* Forecasts, duplicates, repeat complaints and relationships are presented as **signals for human review**, never as facts.
* Safety hazards follow a separate rule-based path and are never ranked below routine work.
* Every user action is written to the audit log.
* Imported rows with problems are kept aside with reasons, never silently dropped.

## 4. Evaluation numbers shown in the demo (synthetic data)

| Module | Result |
|---|---|
| Hotspots | DBSCAN found 12/12 planted hotspots vs 9/12 for the grid baseline; silhouette 0.58 |
| Duplicates | Precision 96%, recall 94% at score threshold 0.40 (96% / 77% at 0.50) |
| Forecasting | XGBoost MAE 0.91 vs 1.18 for the best baseline (≈23% lower) |
| Simulator (3 crews) | Oldest-first leaves safety hazards waiting ≈17 days; CivicPulse policy ≈14.5 hours |
