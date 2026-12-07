# Runbook: deploy a new version

A release is a git tag on `main` (for example `v1.4.0`) whose tests and scans passed. Deploying it takes about
20 minutes. The site is unavailable for about one minute while the backend restarts, so deploy outside office hours
(after 20:00) unless it is an urgent fix.

`$P` is the Compose shorthand from [README.md](README.md). Replace `v1.4.0` with the release you deploy.

## The day before

1. **Read what changes:** `git log --oneline <current tag>..v1.4.0`.
2. **Check the database migrations** in the release:
   ```bash
   git fetch --tags
   git diff --name-only $(git describe --tags --abbrev=0) v1.4.0 -- 'backend/apps/*/migrations/*.py'
   ```
   Migrations must be **backwards compatible** (the old code must still work after them): adding a table, or a
   column that may be empty or has a default, is fine. Removing or renaming a column must be split over two releases
   (first stop using it, then remove it). If a migration is not compatible, plan the rollback before you start
   ([rollback.md](rollback.md), case C).
3. **New settings:** compare the names in the example file with the server's file. Every line this prints is a
   setting the new version knows about that the server has not set; read its comment in `deploy/prod.env.example`
   and decide.
   ```bash
   git show v1.4.0:deploy/prod.env.example | grep -o '^[A-Z_0-9]*=' | sort > /tmp/new.txt
   grep -o '^[A-Z_0-9]*=' deploy/prod.env | sort > /tmp/now.txt
   comm -23 /tmp/new.txt /tmp/now.txt
   ```
4. If the change is visible to staff, tell the department heads what changes and when.

## Deploy

1. **Everything healthy now?** `docker compose $P ps`: all running, backend "healthy". In Grafana → Alerting,
   nothing firing. `df -h /` below 80%. Don't deploy on top of an open problem.
2. **Note where you start** (the rollback needs it):
   ```bash
   git describe --tags --always > deploy/previous-release
   echo "$(date -Is) START $(cat deploy/previous-release) -> v1.4.0 by $USER" >> deploy/releases.log
   ```
3. **Fresh backup**, and note the time (a point-in-time restore can go back to just before the deploy):
   ```bash
   date -Is
   docker compose $P exec backup backup-now
   docker compose $P exec backup backup-status      # dump, base and offsite: OK, today
   ```
4. **Get the release:** `git checkout v1.4.0`
5. **Version and settings:** set `APP_VERSION=v1.4.0` in `deploy/prod.env` (dashboards and error reports show it),
   and add any new settings from step 3 of the day before.
6. **Build and start.** The backend applies the database migrations and collects static files by itself when it
   starts:
   ```bash
   docker compose $P build backend web
   docker compose $P up -d
   docker compose $P logs -f --tail 50 backend       # wait for "Booting worker"; Ctrl+C to stop following
   docker compose $P ps                              # backend "healthy" again (up to 2 minutes)
   ```
   If a migration fails, the backend stops and the log shows the error: go to [rollback.md](rollback.md).

## Check (5 minutes)

1. `curl -fsS https://<your domain>/api/health/` answers `{"status": "ok", …}`.
2. Sign in as a staff member, open the complaint list, the map and one complaint with a photo.
3. As a citizen (staging number or your own), open "My complaints".
4. `docker compose $P exec backend python manage.py verify_audit_log` reports the chain is intact.
5. Watch Grafana for 15 minutes: error rate and response time as before the deploy, the job queue emptying.

All good:

```bash
echo "$(date -Is) DONE v1.4.0 by $USER" >> deploy/releases.log
```

Tell the team in the group, with the release notes. Anything wrong that is not a one-line settings fix: roll back
([rollback.md](rollback.md)) first, investigate afterwards.

## Notes

- `deploy/releases.log` is the history of what ran when. Keep it; incident reviews use it.
- Master data (wards, departments, categories, staff) is **not** part of a deploy: see
  [add-ward-or-department.md](add-ward-or-department.md).
- Only the monitoring or backup services changed? `docker compose $P up -d --build <service>` restarts just those.
