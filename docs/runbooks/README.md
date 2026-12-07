# Runbooks

Step-by-step procedures for running CivicPulse in production (phase P8). Each one is written so that a team member
who did not build the feature can follow it alone, on the server, with only this page open.

| When | Runbook | Time |
|---|---|---|
| Putting a new version live | [deploy.md](deploy.md) | 20 min |
| A new version is broken | [rollback.md](rollback.md) | 10–60 min |
| Database lost, records deleted by mistake, monthly drill | [restore.md](restore.md) (log: [restore-log.md](restore-log.md)) | under 1 h |
| A password or key must change (yearly, someone left, a leak) | [rotate-secrets.md](rotate-secrets.md) | 10 min per secret |
| An alert fired, or the site misbehaves | [incident.md](incident.md) | – |
| Attack, data leak, hacked account | [../security/incident-response.md](../security/incident-response.md) (CERT-In, 6 hours) and [../privacy/breach-response.md](../privacy/breach-response.md) (DPDP) | – |
| GVMC adds a department or changes wards | [add-ward-or-department.md](add-ward-or-department.md) | 30 min |

## Before any runbook

Sign in to the server and go to the repository folder (here `/home/ubuntu/civic-pulse`; use yours). Every runbook
uses the same shorthand for the Compose files:

```bash
cd /home/ubuntu/civic-pulse
P="-f docker-compose.prod.yml -f docker-compose.monitoring.yml -f docker-compose.backup.yml --env-file deploy/prod.env"
docker compose $P ps          # every service "running", backend "healthy"
```

Rules for everyone:

- **Write down what you do** as you do it: time, command, result. Incidents and audits need it.
- **Never paste a password, key or token** into a chat, a ticket, git or these documents. Secrets live only in
  `deploy/prod.env` (and `deploy/backup.env`, `deploy/monitoring.env`) on the server and in the team's offline
  password manager.
- **Back up before anything risky:** `docker compose $P exec backup backup-now`.
- When a runbook is wrong or unclear, fix the runbook in the same week.
