# Sequence diagrams

## 1. A citizen submits a complaint

![Submit a complaint](diagrams/seq-submit.png)

The submission is one database transaction; the duplicate and repeat checks run after it and can never lose the
complaint if they fail. The citizen gets the tracking number, the ward, the deadline and the priority at once.

## 2. Repair evidence and verification

![Repair verification](diagrams/seq-verification.png)

Field staff cannot close a complaint themselves. Their before/after photos are checked automatically (camera time
order, distance from the complaint, metadata present) and a reviewer from the same department decides.

## 3. Weekly forecast job

![Forecast job](diagrams/seq-forecast-job.png)

Each horizon keeps whichever model had the lowest error on the most recent 13 weeks, so a simple baseline wins when
it is better. The comparison is stored with the model and shown on the Predictions page.

## 4. Importing complaints from a CSV file

![CSV import](diagrams/seq-import.png)

Validation and import are two steps, so the administrator sees the data-quality report before anything is created.
Rows with problems are stored with their reasons, never silently dropped.
