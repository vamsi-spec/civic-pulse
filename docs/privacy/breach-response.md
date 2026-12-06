# Personal data breach procedure

CivicPulse – Greater Visakhapatnam Municipal Corporation (GVMC). Production phase P7.

This procedure covers a **personal data breach**: any unauthorised access, disclosure, change, loss or destruction of
personal data held by CivicPulse (citizens' names, mobile numbers, complaint locations and photos, staff accounts).
It meets the duties in the Digital Personal Data Protection Act 2023 (s.8(6)), the DPDP Rules 2025 (Rule 7) and the
CERT-In Directions of 28 April 2022.

## 1. People

| Role | Who | Does |
|---|---|---|
| Incident lead | System administrator on duty | Runs this procedure, keeps the incident log |
| Grievance Officer | Set in `GRIEVANCE_OFFICER_*` (shown on `/privacy`) | Informs affected people, answers their questions |
| Approver | Municipal Commissioner or a person they name | Approves notices to the Board and to the public |
| Technical team | Project team / IT cell | Containment, evidence, fixes |

Keep this table, with phone numbers, printed next to the server and in the runbook folder.

## 2. Deadlines (from the moment anyone notices)

| When | What | To whom |
|---|---|---|
| At once | Contain (section 3) and start the incident log | – |
| **6 hours** | Report the cyber security incident | CERT-In: incident@cert-in.org.in, form on cert-in.org.in |
| **Without delay** | Short intimation: what happened, when, likely effect | Data Protection Board of India |
| **Without delay** | Notice to each affected person (section 5) | Citizens / staff affected, by SMS and in the app |
| **72 hours** | Detailed report: facts, cause, people affected, measures taken, findings | Data Protection Board of India |

If something is not known yet, report what is known on time and send updates.

## 3. Contain

1. Note the time noticed, who noticed and how. Start `incident-<date>.md` and write every step with its time.
2. Stop the leak without destroying evidence:
   - leaked password or token: deactivate the account (Users & Roles → deactivate signs it out everywhere);
   - leaked server secret: rotate `DJANGO_SECRET_KEY` (signs everyone out), the database, MinIO and SMS keys;
   - an attacker on the server: take the site offline (`docker compose -f docker-compose.prod.yml stop web`) and keep
     the containers for evidence;
   - wrong data sent out (SMS, email, export): stop the worker (`... stop worker beat`) so nothing more goes out.
3. Preserve evidence: copy the server logs, the Nginx access log and the database (`pg_dump`) to a separate disk.
   Run `python manage.py verify_audit_log` and save its output: it shows whether the audit log was altered.

## 4. Assess

- Which data: names, mobile numbers, complaint locations, photos, staff emails, password hashes?
- How many people, and which wards?
- Is the data encrypted or useless to the receiver (for example, only hashed passwords)?
- What harm is likely (calls to citizens, identifying who complained about whom, phishing of staff)?

The Message Outbox and the audit log show who was sent what and who opened which records.

## 5. Tell the people affected

Plain language, English and Telugu, through every channel available (SMS, the in-app bell, email for staff).
The DPDP Rules require the notice to say: what happened and when, what data is affected, the likely consequences,
what GVMC has done and is doing, what the person can do to protect themselves, and who to contact.

> **SMS (English):** GVMC CivicPulse: on {date} some of your details ({what}) may have been seen by someone not
> allowed to. We have {measure}. Be careful of calls asking for codes or money. Details and help: {link} or {phone}.
>
> **SMS (Telugu):** GVMC CivicPulse: {date}న మీ కొన్ని వివరాలు ({what}) అనుమతి లేని వ్యక్తికి కనిపించి ఉండవచ్చు.
> మేము {measure}. కోడ్‌లు లేదా డబ్బు అడిగే కాల్స్ పట్ల జాగ్రత్తగా ఉండండి. వివరాలు, సహాయం: {link} లేదా {phone}.

(These need DLT template registration in advance: register them with the other templates in P4.)

## 6. Fix and learn

1. Fix the cause; check the fix with a test.
2. Restore service; watch the logs closely for 7 days.
3. Within 14 days: a short review (what happened, why, what changes), filed with the incident log.
4. Update this procedure and the runbooks if anything in them did not work.

## 7. Records

Keep the incident log, evidence, notices sent and the Board's correspondence for at least **one year** (DPDP Rules
2025 require logs of personal data processing for a year). Server logs are kept 180 days in India (CERT-In; P8).
