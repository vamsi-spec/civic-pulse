# Live demo script (about 10 minutes)

For the final review, with the backend running (live mode). The demo-mode version without a server is in
`civicpulse-frontend/docs/DEMO_SCRIPT.md`.

> The data now uses the 98 real GVMC wards. The demo officer covers wards 31–34 (old town); hotspot HS-01 is in
> ward 33. Update the quoted figures (hotspots found, F1, forecast errors) from `python manage.py evaluate_models`.

## Before the review (15 minutes earlier)

1. Start Docker Desktop, then in `C:\civic-pulse`: `docker compose up -d`
2. Reset the data so every number matches this script:
   `docker compose exec backend python manage.py seed_demo --reset` then
   `docker compose exec backend python manage.py run_job all` (takes 1–2 minutes)
3. Start the website: in `civicpulse-frontend`, `npm run dev:live`. Or open the deployed HTTPS link.
4. Open four browser profiles (or one normal and one private window per role) and sign each one in before the
   talk, so switching roles takes one click. There are no role shortcuts on the sign-in page any more; it works
   like a government portal:
   - **Citizen** (tab *Citizens → Sign in*): mobile **98480 12345**, the captcha, then the 6-digit SMS code.
   - **Staff** (tab *GVMC officials*): mobile number, employee ID or email (**demo.officer@civicpulse.in**,
     **demo.field@…**, **demo.reviewer@…**), password `Demo@1234`, the captcha, then the SMS code sent to the
     registered mobile.
   - Without an SMS gateway (`SMS_BACKEND=console`) the code is shown on screen, so the demo needs no phone.
     `seed_demo` prints every demo account with its mobile number and employee ID at the end.
   - To show registration live, use a new number on *Citizens → Register*: name, gender, address, PIN code, ward,
     the privacy consent, the captcha, then the SMS code.
   Keep `http://localhost:8000/api/docs/` open in another tab.
5. Have your phone with a photo of a pothole ready, or a picture on the laptop.

Backup plan: if the backend fails, stop it and run `npm run dev` (demo mode). Every screen works the same on the
demo data; say that this is the offline demo.

## 1. Problem and idea (45 s) – Landing page

"Municipal systems register complaints one by one. CivicPulse looks at all of them together: it finds hotspots and
duplicates, ranks work with an explainable score, verifies repairs with photo evidence and forecasts where
complaints will come next. Everything you will see now is saved in a real database through a REST API."

## 2. Citizen (1 min 30 s)

* **Report Complaint.** Type "big pothole near the bus stop, two wheelers falling" – the category suggestion
  appears from the server's classifier. Add the photo, tap the map. Submit.
* Point out the answer: tracking number, ward found from the location, deadline from the category, priority.
* **My Complaints** – the timeline shows "Submitted".

## 3. Ward officer (3 min)

* **Dashboard.** KPIs and charts now come from the database. Click a high-risk ward → forecast and reasons.
* **Complaints.** The new complaint is on top. Open it: **Why this priority?** (five components), the deadline-risk
  card (say honestly: "prototype – the synthetic data has no learnable delay pattern"). **Assign** to field staff.
* **Priority Queue.** Move the Overdue weight → the list re-ranks; safety issues stay pinned.
* **Duplicate Review.** One pair: distance, time gap, text similarity, combined score. Confirm it → the complaints are
  grouped. "Measured F1 0.91 against the planted duplicates."
* **Hotspots.** "DBSCAN finds all 12 planted hotspots; a simple grid finds 10." Click one → its complaints.

## 4. Field staff → reviewer (2 min)

* **Field staff → My Jobs.** Open the assigned complaint → Start work → upload before and after photos → Mark
  resolved. Point out the automatic checks (time order, distance from the complaint).
* **Reviewer → Verification Queue.** The upload is on top with its checks → **Approve & close**.
* Back as **citizen**: the timeline now shows Assigned → In Progress → Resolved → Closed.

## 5. Commissioner (2 min)

* **Predictions.** 7/14/30-day forecasts with the measured model comparison: "for one week a 4-week average wins;
  the ML models win from two weeks out. The system picks the best per horizon automatically."
* **Resource Simulator.** Run on the server; compare Oldest first, CivicPulse score and Optimised (ILP).
* **Issue Relationships.** Drain blockage → waterlogging, about one week later.
* **Service Fairness.** Gini, Lorenz curve, blind-spot wards.

## 6. Administrator (1 min)

* **Data Import.** Load the sample file: 7 valid, 5 flagged with reasons → Import → 7 new complaints exist.
* **Audit Log.** Every action from this demo is at the top, with user, role and time.
* Optional: show `/api/docs/` – "every endpoint documented from the code".

## Closing (15 s)

"CivicPulse doesn't replace officers or field inspection. It gives them measured, explainable signals, so limited
crews go where they matter most, and every decision stays on record."

## Likely questions

| Question | Short answer |
|---|---|
| Is the data real? | Synthetic, generated for Visakhapatnam's wards with real weather, so the methods can be measured against known answers. The import pipeline accepts real exports. |
| Why DBSCAN and not k-means? | The number of hotspots is unknown and most complaints are not in a hotspot; DBSCAN needs neither a k nor forces every point into a cluster. |
| How is priority explainable? | It is a weighted sum of five named components; the weights are visible and editable, and each complaint shows its breakdown. |
| Why is the deadline-risk model weak? | In the generator, delays are random, so there is nothing to learn; we report that instead of an inflated number. |
| What stops field staff closing their own jobs? | The server: field staff can only mark Resolved; only a reviewer of that department can close, after looking at the photo evidence. |
| How does it scale? | Tested with 50,000 extra complaints (load test); indexes, database aggregates and a compact map endpoint keep responses fast. |
