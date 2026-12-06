# CivicPulse – Demo Script (≈8 minutes)

Use this for the review presentation or the walkthrough video. Start with `npm run dev` (or the live link) and use "Reset demo data" in the user menu before you begin.

## 1. Introduction (30 s) – Landing page
* "Municipal systems register complaints well but analyse them one by one. CivicPulse looks at all complaints together to find hotspots, prioritise transparently, verify repairs and plan ahead."
* Scroll through the problem, the Collect → Analyze → Predict → Recommend flow and the features. Click **Open Demo**.

## 2. Citizen (1 min)
* Sign in as **Citizen**. Show the city snapshot on Home.
* **Report Complaint** → Pothole → description + photo → tap the map (ward detected automatically) → Submit. Note the ID.
* **My Complaints** → show the progress tracker.

## 3. Ward Officer (2.5 min)
* Switch to **Ward Officer** (top-right menu).
* **Dashboard:** KPIs, ward density map with hotspots, click Ward 33 (old town, hotspot HS-01) → risk panel and forecast; Recommended Actions with reasons.
* **Complaints:** the new complaint is on top with a "New" badge → open it → **Why this priority?** → Assign to a field staff member.
* **Priority Queue:** drag the *Overdue* weight down → list re-ranks, stability score changes. Point out safety hazards pinned on top.
* **Duplicate Review:** show a pair; move the threshold slider → precision/recall change.
* **Hotspots:** click HS-01 → individual complaints; toggle Grid baseline (DBSCAN 12/12 vs grid 9/12).

## 4. Field Staff → Reviewer (1.5 min)
* Switch to **Field Staff** → My Jobs → open an assigned job → Start work → add before and after photos → Mark resolved.
* Switch to **Reviewer** → Verification Queue → new upload on top → show the three checks → Approve & close.

## 5. Commissioner (2 min)
* **Predictions:** 7 vs 30 days, rainfall overlay, model comparison table (XGBoost vs baselines).
* **Resource Simulator:** 3 crews → compare Oldest-first vs CivicPulse score on safety wait. Lower crews to 1 to show divergence. Point to the SIMULATED banner.
* **Issue Relationships:** click Drain Blockage → link to Waterlogging.
* **Service Fairness:** Gini, Lorenz curve, blind-spot wards.

## 6. Administrator (30 s)
* **Data Import** → Try the sample file → data-quality report (7 valid, 5 flagged, none dropped).
* **Audit Log** → every action from this demo is listed at the top.

## Closing line
"CivicPulse doesn't replace officers or field inspection. It gives them explainable signals, so limited crews go where they matter most, and every decision stays accountable."
