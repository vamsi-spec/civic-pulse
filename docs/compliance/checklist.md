# CivicPulse compliance checklist

Production phase P7 (5 Dec 2026). Each requirement links to the place where it is built and the test or document
that proves it. Paths are relative to the project root. **Met** / **Partial** / **Planned (phase)** / **Owner action**
(needs a decision or a signature from GVMC, not code).

Related: `docs/security/asvs-l2.md` (OWASP ASVS L2), `docs/security/incident-response.md` (CERT-In runbook),
`docs/privacy/breach-response.md` (DPDP breach steps), `docs/runbooks/` (operations runbooks, phase P8).

## 1. Digital Personal Data Protection Act 2023 and DPDP Rules 2025

| # | Requirement | Status | Where it is built | Evidence |
|---|---|---|---|---|
| D1 | Notice in clear language, English and an Eighth Schedule language, before collecting data (s.5, Rule 3) | Met | `src/pages/public/PrivacyNotice.jsx` (`/privacy`), Telugu in `src/i18n/te.js`; `/api/public/privacy/` | `tests/test_privacy_p7.py` (notice endpoint) |
| D2 | Consent: free, specific, recorded with notice version and time (s.6) | Met | Consent checkbox on citizen sign-in; `User.privacy_version`, `privacy_accepted_at`; `apps/privacy/services.accept` | `tests/test_privacy_p7.py` (consent required, re-consent on new version) |
| D3 | Withdraw consent as easily as given (s.6(4)) | Met | "Delete my account" in Account page (`YourDataCard`) | `tests/test_privacy_p7.py` (erase) |
| D4 | Purpose limitation and data minimisation (s.4, s.6) | Met | Complaint form asks only name, phone, location, photo; officers see phone only for their wards (`representation.can_see_personal`) | `tests/test_permissions.py` |
| D5 | Right to access a summary of data (s.11) | Met | `/api/privacy/my-data/` download (JSON) | `tests/test_privacy_p7.py` (export) |
| D6 | Right to correction and erasure (s.12) | Met | Name/phone edit; erasure anonymises complaints to "Citizen (details removed)" and keeps the civic record | `tests/test_privacy_p7.py` |
| D7 | Grievance redressal, response within 90 days (s.13, Rule 14) | Met | `PrivacyRequest` with 90-day due date; admin page `PrivacyRequests`; officer contact from `GRIEVANCE_OFFICER_*` | `tests/test_privacy_p7.py` (due date, resolve) |
| D8 | Erase when purpose served; retention limits (s.8(7), Rule 8) | Met | Nightly `retention` job (03:45): photos and personal fields of closed complaints after `RETENTION_*_DAYS`; logs kept 1 year (Rule 6) | `tests/test_privacy_p7.py` (retention job) |
| D9 | Reasonable security safeguards (s.8(5), Rule 6) | Met | See `docs/security/asvs-l2.md`; encryption at rest **Planned (P8)** | ASVS checklist |
| D10 | Breach intimation to Data Protection Board and to each affected person (s.8(6), Rule 7, 72 hours) | Met (process) | `docs/privacy/breach-response.md` with templates | Tabletop exercise before pilot (Owner action) |
| D11 | Children's data: verifiable parental consent (s.9) | Partial | Notice asks under-18s to file through a parent; no age check (complaints are civic, no tracking or profiling) | Owner action: GVMC legal to confirm approach |
| D12 | Processors under contract (s.8(2)) | Owner action | SMS gateway (MSG91), hosting provider, email: data processing agreements needed | List in `docs/privacy/breach-response.md` |
| D13 | Government exemption for state functions (s.7(b), s.17) | Owner action | GVMC may rely on it for some processing; the system follows full DPDP duties anyway | — |

## 2. CERT-In Directions of 28 April 2022

| # | Requirement | Status | Where it is built | Evidence |
|---|---|---|---|---|
| C1 | Report listed incidents to CERT-In within 6 hours | Met (process) | `docs/security/incident-response.md` (types, steps, contacts, report form) | Tabletop exercise before pilot (Owner action) |
| C2 | Name a Point of Contact and send details to CERT-In | Owner action | Table in `incident-response.md` | GVMC IT to fill and submit |
| C3 | Synchronise clocks with NIC or NPL NTP servers | Met (config) | chrony set-up in `incident-response.md` (`time.nplindia.org`, `samay1.nic.in`); containers use host clock | `chronyc tracking` output recorded at go-live |
| C4 | Keep ICT logs 180 days within India | Partial → **Planned (P8)** | Audit log in database (kept 1 year, hash-chained); container log rotation `x-logging` in `docker-compose.prod.yml`; central 180-day store with Loki in P8 | `verify_audit_log`; P8 |
| C5 | Provide logs and information on CERT-In request | Met (process) | Export commands in `incident-response.md` (audit CSV, Nginx, container logs) | — |
| C6 | Hosting in India | Owner action | Deploy guide recommends an Indian region (MeitY-empanelled cloud or State Data Centre) | `deploy/README.md` |

## 3. GIGW 3.0 (Guidelines for Indian Government Websites and Apps) and WCAG 2.1 AA

| # | Requirement | Status | Where it is built | Evidence |
|---|---|---|---|---|
| G1 | WCAG 2.1 AA accessibility | Met (automated) | Skip link, focus trap in `Modal`, live regions for toasts, chart data tables, contrast fixes (P5) | `npm run a11y` (`scripts/a11y-lint.mjs`), axe checker `?axe=1`; manual screen-reader test **Planned (P11)** |
| G2 | Bilingual: English and the state language | Met | Telugu for citizen and field pages (`src/i18n/te.js`, `LanguageSwitch`) | Language switch on every citizen page |
| G3 | Mobile-friendly, works on low bandwidth, offline | Met | PWA, service worker, offline queue (P5) | Lighthouse PWA check |
| G4 | Privacy policy, terms, contact, grievance officer on the site | Met | `/privacy` page with officer contact | — |
| G5 | Security: HTTPS, security audit before hosting | Partial | HTTPS, headers, scans in CI (`deploy/ci/security.yml`); **external security audit** by a CERT-In empanelled auditor needed before hosting | Owner action |
| G6 | Ownership statement, last updated date, government branding | Owner action | Footer text to be supplied by GVMC | — |
| G7 | Content review, archival, feedback mechanism | Partial | Citizen feedback on resolution (P3); content policy is GVMC's | — |

## 4. Engineering controls that support all three

| # | Control | Status | Evidence |
|---|---|---|---|
| E1 | Tamper-evident audit log, verified nightly | Met | `apps/core/audit_chain.py`, `verify_audit_log`, beat `audit_check` 01:30 |
| E2 | Malware scan of uploads | Met | `apps/core/virus.py`; `tests/test_security_p7.py` |
| E3 | Admin access only from GVMC networks | Met | `ADMIN_ALLOWED_NETWORKS`; `tests/test_security_p7.py` |
| E4 | Dependency and code scanning | Met (needs repo) | `deploy/ci/security.yml` (bandit, pip-audit, npm audit, Trivy, ZAP); blocking merges needs branch protection **Planned (P9)** |
| E5 | Backups encrypted, restore tested | Planned (P8) | — |
| E6 | No personal data in the code repository | Met | `.gitignore` excludes dumps, env files, KML, backups |

## Sign-off

| Role | Name | Date |
|---|---|---|
| Developer | Murali Krishna Danda | |
| Project guide | | |
| GVMC IT / Data Protection contact | | |
