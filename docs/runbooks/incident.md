# Runbook: respond to an incident

An incident is anything that stops citizens or staff from using CivicPulse, loses or exposes data, or could do so
soon. Alerts come by email or Telegram from Alertmanager (`deploy/monitoring/alerts.yml`); a phone call from GVMC
counts too.

`$P` is the Compose shorthand from [README.md](README.md).

## First 10 minutes

1. **Say you are on it** in the team group: "Looking at <alert>, <time>". One person leads; others help when asked.
2. **Is it a security matter?** That means an attack, a hacked account, data seen by the wrong people, malware, a
   defaced page, `AuditChainBroken` or `BreakGlassUsed` without a known reason. If yes, **also** start
   [../security/incident-response.md](../security/incident-response.md): CERT-In must be told within **6 hours** of
   noticing, and personal data adds [../privacy/breach-response.md](../privacy/breach-response.md). Preserve
   evidence before you change anything.
3. **Look:**
   ```bash
   docker compose $P ps                                   # anything not running or not healthy?
   curl -fsS https://<your domain>/api/health/            # database and cache "ok"?
   docker compose $P logs --since 30m --tail 200 backend worker web
   df -h / ; free -m
   tail -3 deploy/releases.log                            # was something deployed just before?
   ```
   Grafana shows when it started and what changed; GlitchTip shows the error and the request.
4. **Decide the level:**

   | Level | Means | Example | Target |
   |---|---|---|---|
   | 1 | Site down or data at risk | `SiteDown`, `BackupFailed` and the database is broken, a leak | fix or roll back within 1 hour |
   | 2 | Works, but badly | `HighErrorRate`, `JobsNotRunning`, SMS not going out | same working day |
   | 3 | Warning | `DiskAlmostFull`, `CertificateExpiringSoon` | within 2 working days |

5. **Level 1 or 2 after a deploy:** roll back first ([rollback.md](rollback.md)), investigate afterwards.

## What each alert means and what to do

| Alert | Likely cause | Do |
|---|---|---|
| `SiteDown` | a container stopped, server full or rebooted, certificate expired | `ps`. Start what is down: `docker compose $P up -d`. Logs of the failing service. Check disk and certificate. |
| `ApiMetricsMissing` | backend down, or `METRICS_TOKEN` differs from `deploy/monitoring/metrics_token` | backend healthy? Same token in both places (see [rotate-secrets.md](rotate-secrets.md)). |
| `HighErrorRate` | a bug (often a fresh deploy), database or Redis problem | GlitchTip for the error. `/api/health/`. Deployed recently: roll back. |
| `SlowResponses` | heavy queries, too few workers, server busy | `docker stats`. Slow requests in Grafana (Loki logs carry the duration). Raise `GUNICORN_WORKERS` if CPU is free. |
| `CertificateExpiringSoon` | the weekly renewal job stopped | Renew by hand (`deploy/README.md`, section 2), then check `crontab -l`. |
| `JobsNotRunning` | worker or beat stopped | `docker compose $P up -d worker beat`, then their logs. |
| `QueueBacklog` | worker stuck or too slow | `docker compose $P exec worker celery -A civicpulse inspect active`. Restart the worker; raise `CELERY_CONCURRENCY` if it is just busy. |
| `JobFailed` | one scheduled job keeps failing | Run it by hand to see the error: `docker compose $P exec backend python manage.py run_job <job>`. |
| `AuditChainBroken` | **someone changed or deleted audit rows** | Security incident. Do not repair. `verify_audit_log` shows the first broken row. Preserve a database copy. |
| `SmsBacklog` | gateway refusing (key, DLT template, balance) or down | Admin → Message outbox: the error on failed messages. Gateway panel. |
| `PrivacyRequestOverdue` | a data-rights request past 90 days | Tell the grievance officer today; Admin → Privacy requests. |
| `DiskAlmostFull` / `DiskNearlyFull` | old images, logs, local backups | `docker system df`. `docker image prune -a` (never `volume prune`). Check `deploy/backup` keeps only what `BACKUP_KEEP_*` says. |
| `MemoryLow` | too many workers for the server | `docker stats`. Lower `GUNICORN_WORKERS` / `CELERY_CONCURRENCY`, re-create. |
| `LogStoreDown` | Loki stopped or its disk is full | `docker compose $P up -d loki`. Logs are still kept by Docker meanwhile (CERT-In 180 days). |
| `BackupFailed`, `BackupMissing`, `WalShippingStopped`, `BackupsNotRunning`, `RestoreCheckOverdue` | backup container, off-site store or key | `docker compose $P exec backup backup-status` and its logs; `deploy/backup/README.md`. Until fixed, a lost database means more lost data: treat as level 1 if more than a day old. |
| `CredentialStuffing`, `AddressesBlocked`, `AccountsLocked` | someone is trying many passwords | Audit Log: which accounts, which addresses. Usually no action (waits, checks and blocks work by themselves). If any sign-in **succeeded** from those addresses: security incident, deactivate the account. |
| `BreakGlassUsed` | the sealed emergency admin signed in | Ask the HoD at once whether it was planned. If not: security incident. Afterwards rotate it ([rotate-secrets.md](rotate-secrets.md)). |
| `RecoveryCodeUsed` | someone signed in with a recovery code | Call the staff member: was it them (lost phone)? If not: deactivate the account, security incident. |
| `SmsBudgetHigh` | many sign-in texts: an SMS-pumping attack or a busy day | Message outbox: same numbers or number ranges again and again means an attack; lower `SMS_DAILY_LIMIT` and keep the captcha on. |

## Telling people

- Site down for more than 15 minutes during office hours: tell the department heads and the commissioner's office
  (contacts in [../security/incident-response.md](../security/incident-response.md), section 2), and again when it
  is back.
- Citizens cannot use the site: GVMC's call centre should know, so they can take complaints by phone and enter them
  later.

## Afterwards: the incident note

Within 3 working days, add a note to `docs/runbooks/incidents/<date>-<short name>.md` (no personal data, no
secrets), and discuss it in the next team meeting. No blame: the question is what lets it happen, not who.

```markdown
# <date> <short name>
- Level, start, noticed, fixed (times):
- What users saw:
- Cause:
- What we did (with times):
- What went well / what slowed us down:
- Actions (owner, date): a test, an alert, a runbook change …
```
