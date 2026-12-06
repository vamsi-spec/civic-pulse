# OWASP ASVS 4.0.3 – Level 2 checklist

CivicPulse, production phase P7 (5 Dec 2026). Each line is a group of ASVS requirements with its status and the
evidence: a file, a setting or an automated test that shows it. **Met** = in place and tested; **Partial** = in place
with a known gap (stated); **Planned** = phase named; **N/A** = does not apply to this system.

Summary (updated 6 Dec 2026, auth plan A1–A6): 50 Met · 3 Partial · 4 Planned · 6 N/A. The gaps are listed at the end.

## V1 Architecture

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 1.1 | Secure development: threat model, security in each phase | Partial | Production plan phases P1–P11; no written threat model yet (see gaps) |
| 1.2 | Components authenticate each other; least privilege between them | Met | Database, Redis, MinIO and ClamAV have no published ports in production (`docker-compose.prod.yml`); MinIO bucket private |
| 1.4 | Access control enforced on the server, in one place | Met | `apps/accounts/permissions.py` (role classes), `apps/accounts/scope.py` (officer wards); `tests/test_permissions.py` |
| 1.5 | Input and output handled in trusted layers | Met | DRF serializers and `apps/complaints/services.py`; React escapes all output |
| 1.6 | Cryptographic keys managed outside code | Met | `DJANGO_SECRET_KEY`, database, S3, SMS keys from the env file; `settings/prod.py` refuses a short or default key |
| 1.14 | Configuration: separate environments, secure defaults | Met | `APP_MODE` demo/production (P1); production defaults in `settings/prod.py`; `tests/test_modes.py` |

## V2 Authentication

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 2.1.1–2.1.6 | Passwords at least 10 characters, no truncation, change allowed | Met | `AUTH_PASSWORD_VALIDATORS` (min 10), password change in Account page; `tests/test_security.py` |
| 2.1.7 | Check passwords against breached password lists | Met | Have I Been Pwned range API (k-anonymity) + offline sorted list; old passwords rechecked at sign-in (`apps/accounts/breached.py`, `tests/test_auth_a6.py`) |
| 2.2.1 | Anti-automation: rate limits and lockout | Met | Throttles `login` 20/min, `otp` 10/hour, `password_reset` 10/hour; lockout after 5 failures for 15 min (`apps/accounts/security.py`) |
| 2.2.3 | Notify users of account changes | Met | Email on new device, password change/reset, passkey/app changes, recovery code use, lock (`apps/accounts/notices.py`, `tests/test_auth_a5.py`) |
| 2.4 | Password storage: salted adaptive hash | Met | Django PBKDF2 (default 870,000 iterations in Django 5.2) |
| 2.5 | Credential recovery: time-limited single-use links, no hints | Met | Reset link 1 hour, setup link 72 hours, single use (`OneTimeCode`); `tests/test_security.py` |
| 2.7 | Out-of-band codes (SMS OTP): 6 digits, 5 minutes, limited attempts | Met | `OtpRequestView`/`OtpVerifyView`: 3 attempts, 3 codes per 15 min per number, code never stored (hash only), never logged in production |
| 2.8 | One-time passwords (TOTP) for privileged roles | Met | RFC 6238 TOTP, required for admin and commissioner in production (`MFA_REQUIRED_ROLES`); test vectors in `tests/test_security.py` |

## V3 Session management

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1–3.3 | Session tokens not in URLs; new token at sign-in; logout invalidates | Met | JWT in the Authorization header; sign-out blacklists the refresh token; "sign out of all devices" (`tokens_valid_after`) |
| 3.3.2 | Idle and absolute timeouts | Met | Access token 15 min (production), refresh 7 days, rotated on each use |
| 3.4 | Cookie attributes | Met | Only Django admin uses cookies: `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` with HTTPS (`settings/prod.py`) |
| 3.5 | Token-based sessions: signed, revocable | Met | simplejwt with blacklist app; deactivation and password change revoke (`apps/accounts/authentication.py`) |
| 3.7 | Re-authentication before sensitive actions | Met | `require_recent_sign_in` (10 min) on exports, staff changes, settings, passkeys, account deletion; SMS for citizens (`apps/accounts/stepup.py`, `tests/test_auth_a5.py`) |

## V4 Access control

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1 | Deny by default; enforced on the server | Met | `DEFAULT_PERMISSION_CLASSES` IsAuthenticated; per-view role classes; `tests/test_permissions.py` (every role × endpoint) |
| 4.2 | No direct object access across users (IDOR) | Met | Citizens see only their complaints and data; officers only their wards; field staff only their jobs; `tests/test_permissions.py`, `tests/test_privacy_p7.py` |
| 4.3 | Administrative interfaces protected | Met | `ADMIN_ALLOWED_NETWORKS` for admin accounts and `/admin/` (`apps/core/middleware.py`); TOTP required; `tests/test_security_p7.py` |

## V5 Validation, sanitisation, encoding

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1 | Input validation (type, length, range, allow-lists) | Met | DRF serializers; category and status allow-lists in `services.py`; coordinates checked against ward boundaries |
| 5.2 | Sanitisation; no unsafe HTML | Met | React escapes output; the only raw HTML is the server-generated QR code SVG (`AccountSecurity.jsx`) |
| 5.3 | Output encoding; injection-safe queries | Met | Django ORM; the two raw spatial queries use parameters (`apps/geo/spatial.py`) |
| 5.5 | Safe deserialisation | Met | JSON only from clients; `joblib` loads only model files the server itself trained, from its own volume |

## V6 Stored cryptography

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 6.2 | Approved algorithms | Met | SHA-256 (audit chain, code digests), HMAC (TOTP), PBKDF2 (passwords), Django signing (MFA tickets) |
| 6.3 | Secure random | Met | `secrets` module for codes, links and TOTP secrets (`apps/accounts/security.py`); `random` only for synthetic data (bandit B311 skipped with reason) |
| 6.1.2 | Personal data encrypted at rest | **Planned (P8)** | Disk encryption of the server and encrypted backups are part of P8 |

## V7 Errors and logging

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 7.1 | No sensitive data in logs (codes, passwords, full phone numbers) | Met | Phones masked in logs and outbox (`channels.mask`); OTP stored masked; passwords never logged |
| 7.2 | Security events logged (sign-in, failures, access control, admin actions) | Met | Audit log: sign-ins, failures, lockouts, refused admin sign-ins, configuration, exports, downloads |
| 7.3 | Log integrity | Met | Hash-chained audit log, app cannot edit rows, nightly verification with alert (`apps/core/audit_chain.py`, `tests/test_security_p7.py`) |
| 7.4 | Generic error messages | Met | `DEBUG = False` in production; DRF errors without stack traces |
| 7.1.3 | Log retention and time sync | Partial | Rotation in place; 180-day central retention arrives with P8; NTP set-up in `incident-response.md` |

## V8 Data protection

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 8.1 | Server-side protection of sensitive data; no caching of personal data by intermediaries | Met | API responses not cached by Nginx; service worker clears cached API data at sign-out (P5) |
| 8.2 | Client-side: no personal data in local storage beyond need | Met | No tokens in the browser: HttpOnly `__Host-` session cookie + CSRF (auth plan A2); offline queue per user |
| 8.3 | Personal data: minimal, retention, user rights | Met | Purpose-limited views (`representation.py can_see_personal`), retention job, download and erase (`apps/privacy`, `tests/test_privacy_p7.py`) |

## V9 Communications

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 9.1 | TLS for all traffic, TLS 1.2+, HSTS | Met | `https.conf.template`: TLSv1.2/1.3, HSTS 180 days, HTTP redirected |
| 9.2 | Server-to-server TLS | Partial | MSG91 and SMTP over TLS; internal container traffic (database, Redis, MinIO) on the private Docker network without TLS |

## V10 Malicious code

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 10.3 | Dependency integrity and vulnerability checks | Met | `package-lock.json`, pinned ranges; pip-audit, npm audit, Trivy in CI (`deploy/ci/security.yml`) |
| 10.2 | No back doors, time bombs, phone-home | Met | Bandit in CI; no outbound calls except SMS gateway, SMTP and map tiles |

## V11 Business logic

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 11.1 | Steps in order; limits on business actions | Met | Status transitions enforced (`TRANSITIONS`, `ROLE_TARGETS`); complaint submission 30/hour; reopen only within 7 days; `tests/test_workflow_p3.py` |

## V12 Files

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 12.1 | Size limits | Met | Photos 5 MB, evidence 15 MB, CSV 5 MB; Nginx 32 MB |
| 12.2 | File type checked by content | Met | Pillow decodes and re-encodes every photo (removes hidden content and location metadata) |
| 12.3–12.5 | No user-controlled paths; files not executable; served safely | Met | Storage names generated by the server; photos in a private bucket behind signed, expiring links (P6) |
| 12.4.2 | Malware scan of uploads | Met | ClamAV INSTREAM scan of photos and CSV (`apps/core/virus.py`); refused when scanner down; `tests/test_security_p7.py` |

## V13 API

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 13.1 | Same authorisation on every API route; documented API | Met | DRF permission classes; OpenAPI schema (`docs/api.md`) |
| 13.2 | RESTful: methods enforced, content types checked, CSRF where cookies | Met | DRF method routing; JSON/multipart parsers only; JWT header (no cookies) for the API |
| 13.3 | SOAP/XML | N/A | Not used |
| 13.4 | GraphQL | N/A | Not used |

## V14 Configuration

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 14.1 | Repeatable, hardened builds | Met | Dockerfiles, `docker compose -f docker-compose.prod.yml up -d --build`; Trivy image scan |
| 14.2 | Dependencies up to date, unused removed | Met | Weekly pip-audit / npm audit / Trivy |
| 14.3 | No debug or version disclosure | Met | `DEBUG = False`; `server_tokens off` in Nginx |
| 14.4 | HTTP security headers | Met | `deploy/nginx/security-headers.conf`: CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy, COOP, CORP |
| 14.5 | Request validation (Host header, CORS) | Met | `ALLOWED_HOSTS` from env; same-origin site, `CORS_ALLOWED_ORIGINS` empty by default in production |

## Not applicable

V2.3 authenticator lifecycle (no hardware keys), V2.9 cryptographic verifiers, V2.10 service authentication (no
service accounts), V13.3 SOAP, V13.4 GraphQL, V9.2.4 certificate revocation (OCSP stapling left to Let's Encrypt
defaults).

## Gaps and plan

| Gap | Risk | Plan |
|---|---|---|
| No written threat model (1.1) | Risks may be missed | One-page STRIDE model of submit → assign → evidence → close, before the pilot |
| Encryption at rest and encrypted backups (6.1.2) | Stolen disk or backup exposes data | P8: LUKS disk encryption, `age`-encrypted backups |
| Internal traffic without TLS (9.2) | Only an attacker already on the server could read it | Acceptable on a single server; enable TLS if services move to separate machines |
| Central 180-day logs (7.1.3) | Needed for CERT-In | P8: Loki |
| External penetration test | Required before any pilot | College security lab or a CERT-In empanelled auditor, after P8 |
