# Monitoring, logs and alerts (production phase P8)

| Tool | What it does | Where |
|---|---|---|
| Prometheus | Reads metrics every 30 s, keeps 30 days, checks the alert rules (`alerts.yml`) | http://localhost:9090 |
| Alertmanager | Sends alerts by email and Telegram (`alertmanager.yml`) | http://localhost:9093 |
| Loki + Alloy | Every container's log lines, kept **180 days** on this server (CERT-In) | through Grafana |
| Grafana | Dashboard "CivicPulse operations": service levels, API, jobs, complaints, server, logs | http://localhost:3000 |
| node-exporter | Disk, memory, CPU; backup results (written by the backup job) | — |
| blackbox | Uptime checks: Nginx, API health, the public HTTPS address and its certificate | — |
| GlitchTip (optional) | Error reports with the request id; no personal data is sent | http://localhost:8001 |

All ports are bound to `127.0.0.1`. From your laptop: `ssh -L 3000:localhost:3000 user@server`, then open
http://localhost:3000.

## Service levels

| Level | Target | Measured by |
|---|---|---|
| Availability | 99.5% a month (about 3.6 hours down) | "Availability (30 days)" panel, uptime checks |
| Response time | p95 below 500 ms | `civicpulse_http_request_duration_seconds` |
| Data loss | at most 15 minutes | WAL shipped every 5 minutes (`deploy/backup/README.md`) |

## Set up (once)

```bash
# 1. a token shared by the API and Prometheus
python -c "import secrets; print(secrets.token_urlsafe(32))"
#    put it in deploy/prod.env as METRICS_TOKEN=... and, alone on one line, in deploy/monitoring/metrics_token

# 2. Grafana password (and GlitchTip keys if you use it)
cp deploy/monitoring.env.example deploy/monitoring.env      # then edit

# 3. where alerts go (mail server, Telegram bot): until this file exists alerts show only in Alertmanager
cp deploy/monitoring/alertmanager.example.yml deploy/monitoring/alertmanager.yml   # then edit

# 4. the public address to check from inside (skip on a laptop without a domain)
cp deploy/monitoring/targets/public.example.yml deploy/monitoring/targets/public.yml   # then edit

# 5. start everything
docker compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml up -d
```

Use the same two `-f` options for every later `docker compose` command on the server (or set
`COMPOSE_FILE=docker-compose.prod.yml:docker-compose.monitoring.yml` in a `.env` file next to them).

**Also set up one check from outside the server.** If the whole server stops, the alerts on it stop too. A free
external monitor (UptimeRobot, Better Stack, Freshping) checking `https://<domain>/api/health/` every 5 minutes covers
that case.

## Error reports (optional)

```bash
docker compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml --profile errors up -d
docker compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml --profile errors run --rm glitchtip-web ./manage.py createsuperuser
```

Sign in at http://localhost:8001, create an organisation and a Django project, and copy its DSN. Replace
`localhost:8001` in the DSN with `glitchtip-web:8000` (the backend reaches it inside Docker) and put it in
`deploy/prod.env` as `SENTRY_DSN=...`. Restart `backend worker beat`. Sentry's cloud also works, but GlitchTip keeps
the reports on this server in India.

## Check that it works

| Check | How |
|---|---|
| Prometheus reads everything | http://localhost:9090/targets: all targets **UP** |
| Metrics page is private | `curl -i https://<domain>/api/metrics/` → 404 |
| Logs arrive | Grafana → Explore → Loki → `{service="backend"} \| json` |
| Log retention | `docker compose ... exec loki cat /etc/civicpulse/loki.yml \| grep retention_period` → 4320h |
| One request end to end | copy `X-Request-ID` from the browser's network tab into the dashboard's "Request id" box |
| An alert reaches you | `docker compose ... stop worker beat`; about 15 minutes later **JobsNotRunning** arrives; start them again |
| Disk alert | Prometheus → Alerts shows DiskAlmostFull as inactive (green) |

## Alerts

Defined in `alerts.yml`; each names its runbook.

| Alert | Fires when | Severity |
|---|---|---|
| SiteDown | an uptime check fails for 2 min | critical |
| ApiMetricsMissing | Prometheus cannot read the API for 5 min | critical |
| HighErrorRate | more than 5% server errors for 5 min | critical |
| SlowResponses | p95 above 500 ms for 15 min | warning |
| CertificateExpiringSoon | HTTPS certificate expires within 14 days | warning |
| JobsNotRunning | the every-minute outbox job has not run for 10 min (beat or worker down) | critical |
| QueueBacklog | more than 50 tasks waiting for 15 min | warning |
| JobFailed | a background job's last run failed | warning |
| AuditChainBroken | the nightly audit log check failed | critical |
| SmsBacklog | a message has waited more than 15 min | warning |
| PrivacyRequestOverdue | a DPDP request is past 90 days | warning |
| DiskAlmostFull / DiskNearlyFull | disk above 80% / 90% | warning / critical |
| MemoryLow | less than 10% memory free for 10 min | warning |
| LogStoreDown | Loki down for 10 min | warning |
| BackupFailed / BackupMissing | a backup step failed / no good dump, base backup, off-site or photo copy for 26 h | critical |
| WalShippingStopped | WAL not shipped for 30 min (point-in-time restore falling behind) | critical |
| RestoreCheckOverdue | the weekly test restore has not worked for 8 days | warning |
| BackupsNotRunning | no backup metrics for 1 h (backup container stopped) | warning |
| CredentialStuffing | more than 30 failed sign-ins a minute for 5 min | critical |
| AddressesBlocked / AccountsLocked | an address blocked after 100 failures / more than 2 accounts locked in an hour | warning |
| SmsBudgetHigh | more than 80% of the day's sign-in texts used (SMS pumping) | warning |
| BreakGlassUsed / RecoveryCodeUsed | the sealed emergency admin signed in / a recovery code was used | critical / warning |

## What is in the logs

Every line from the API, the workers and Nginx is one JSON object with `time`, `level`, `logger`, `msg` and
`request_id`. Request lines add `method`, `path` (no query string), `status`, `ms`, `user_id` and `role`; Nginx lines
add the client address. No names, phone numbers, passwords, codes or request bodies are logged. Lines are kept 180 days
and then deleted by Loki's compactor.
