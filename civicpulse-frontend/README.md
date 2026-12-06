# CivicPulse – Demo Website

Frontend prototype of **CivicPulse: Municipal Grievance Intelligence & Preventive Decision-Support System**.
Final Year Project, B.Tech CSE (2023–27), Anil Neerukonda Institute of Technology and Sciences (ANITS), Visakhapatnam.
Guide: Mrs. Y. Padma Sri.

> All data in this demo is **synthetic** (generated for Visakhapatnam) and labelled "Illustrative / Demo Data" on every screen.

## Run it locally

Requires Node.js 18 or newer.

```bash
npm install
npm run dev          # opens http://localhost:5173
```

Click **Open Demo** and pick a role. Switch roles any time from the user menu (top right). **Reset demo data** in the same menu undoes everything you changed.

| Role | Demo user | Main screens |
|---|---|---|
| Citizen | Lakshmi Prasanna | Report, My Complaints, Track |
| Ward Officer | K. Ravi Teja | Dashboard, Map, Complaints, Priority Queue, Alerts, Duplicates, Hotspots, Repeats, Analytics |
| Field Staff | B. Suresh Kumar | My Jobs (photo evidence), Map |
| Reviewer | M. Anitha Devi | Verification Queue, Alerts, Duplicates, Complaints |
| Commissioner | Dr. S. Venkatesh | Dashboard, Predictions, Simulator, Relationships, Fairness |
| Administrator | P. Harsha Vardhan | Users, Categories & SLAs, Weights, Data Import, Audit Log |

## Build and deploy (free)

```bash
npm run build        # creates the dist/ folder
npm run preview      # check the production build at http://localhost:4173
```

**Netlify (drag and drop, no account setup needed beyond sign-in):** run `npm run build`, open https://app.netlify.com/drop and drag the `dist` folder onto the page. You get a public link in seconds. `netlify.toml` and the SPA redirect are already configured.

**Vercel:** push this folder to GitHub, import the repo at https://vercel.com/new, keep the defaults (framework: Vite). `vercel.json` handles page routing.

## Demo data

`public/data/` holds the generated data: the 98 real GVMC wards, 4,150 complaints (Nov 2025 – Nov 2026), hotspots, duplicate pairs,
repeat complaints, forecasts, weather, issue relationships, equity indicators, evidence and an audit log.
To regenerate (same seed → same data):

```bash
npm run generate-data
```

## Project structure

```
src/
  services/      data access layer (demo JSON now, Django REST API later)
  pages/         public, citizen, officer, insights, field, reviewer, admin
  components/    layout, ui kit, map, charts
  context/       auth (demo roles), filters, toasts
  utils/         formatting, CSV, geo, image, simulator
scripts/         demo data + placeholder image generators
docs/            FRONTEND_MODULES.md (report summary), DEMO_SCRIPT.md (walkthrough)
```

## Tech

React 18 · Vite 5 · Tailwind CSS 3 · React Router 6 · React-Leaflet 4 (OpenStreetMap / CARTO tiles) · Recharts 2 · lucide-react

## Build status

| Phase | Status |
|---|---|
| 1 Setup, design, landing, login, role layouts | ✅ |
| 2 Demo data | ✅ |
| 3 Dashboard & map | ✅ |
| 4 Complaints & citizen pages | ✅ |
| 5 Core analytics | ✅ |
| 6 Insights | ✅ |
| 7 Field, reviewer, admin | ✅ |
| 8 Polish & deploy | ✅ |

## Next: the real system

The backend (Django REST + PostgreSQL/PostGIS + analytics engine) replaces the functions in `src/services/` with API calls.
See the project's build plan for phases.
