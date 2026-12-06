# Data model

![ER diagram](diagrams/er-overview.png)

This overview shows the main tables and their key columns. The complete diagram with every column is generated from
the models by `python manage.py export_docs` (`generated/er-diagram.md`).

## Tables

| Table | One row is | Notes |
|---|---|---|
| **User** | A person who signs in | Email login; `role` is one of citizen, officer, field, reviewer, commissioner, admin. Field staff and reviewers belong to a department; officers cover wards. |
| **Department** | A municipal department (Roads, Drainage, …) | |
| **Category** | A complaint type | `severity` (0–1) feeds the priority score, `sla_hours` sets the deadline, `is_safety` raises an alert at once. |
| **Ward** | One of the 98 real GVMC wards (2024 boundaries) | Boundary as GeoJSON, estimated population, density, outside indicators (drainage coverage, road density). |
| **WeatherDay** | Rainfall and temperature for one day | Real Open-Meteo history; used by forecasts and stored on each complaint. |
| **Complaint** | One grievance | Location, ward, category, status, deadline, priority score with its components, safety and overdue flags, links to duplicates and repeats, weather context, `is_synthetic`. |
| **StatusEvent** | One step in a complaint's timeline | Who changed the status, when, and why. Never edited. |
| **Evidence** | Before/after repair photos | Automatic checks: camera time order, distance from the complaint, metadata present; reviewer decision. |
| **IssueGroup** | Complaints confirmed to be the same problem | Created by duplicate review. |
| **Alert** | Something that needs attention | Safety (on submission), Overdue (scan every 15 min), Cluster (new hotspot). |
| **DuplicateCandidate** | A pair of complaints that may be the same issue | Distance, time gap, text similarity, score, review status. |
| **RecurrenceLink** | A complaint reported again after an earlier one was closed | Gap in days, distance, review status. |
| **HotspotRun / Hotspot** | One clustering run and the clusters it found | Parameters and quality metrics per run; members, dominant category and trend per hotspot. |
| **ModelVersion** | A trained model and its evaluation | Forecast (per horizon), classifier or deadline-risk; metrics of every model compared. |
| **ForecastRun** | The forecasts produced by one job | Stored as JSON; the newest is marked current. |
| **ImportBatch / ImportRow** | One uploaded CSV file and its lines | Problems per line are kept; committed rows point to the complaint they created. |
| **SystemConfig** | Settings edited on the Weights page | Priority weights, duplicate and hotspot thresholds, demo-dataset facts. |
| **AuditLog** | One recorded action | Who, role, what, which record, details, IP address. |

## Complaint life cycle

![Complaint states](diagrams/complaint-states.png)

| Role | May set |
|---|---|
| Ward officer | Open, Assigned, In Progress, Resolved, Reopened, Merged |
| Field staff | In Progress, Resolved – only for jobs assigned to them |
| Reviewer | Closed, Reopened, In Progress – only for their department |
| Administrator | Any allowed change |

Changes that are not arrows in the diagram (for example Open → Closed) are refused by the server whatever the role.

## Keys and integrity

* Public codes (`CP-AP-00001`, `EV-001`, `AL-001`, `DP-001`, `RC-001`, `IB-001`) are unique and are what the API and
  the screens use; database ids stay internal.
* Reference data (category, department, ward) is protected from deletion while complaints use it.
* Deleting a complaint deletes its timeline, evidence and intelligence links; deleting a user keeps the complaints
  and the audit log (the name is stored on each record).
* Indexes: ward + status, category + created time, department + status, plus single-column indexes on status,
  priority, safety, overdue, created and due times.
