# Runbook: restore from backup

Backups are described in `deploy/backup/README.md`. You need: shell access to the server, the **private key**
(`AGE-SECRET-KEY-1...`, kept off the server) saved in a file only you can read, e.g. `/root/age.key`, and 1 hour.

Below, `P` stands for the production compose files and `S` for the staging ones:

```bash
P="-f docker-compose.prod.yml -f docker-compose.monitoring.yml -f docker-compose.backup.yml"
S="-p civicpulse-staging -f docker-compose.prod.yml -f docker-compose.backup.yml --env-file deploy/staging.env"
KEY="-v /root/age.key:/keys/age.key:ro"
```

## A. Monthly drill: restore yesterday's backup into staging (target: under 1 hour)

This is the P8 "done when" check, and the proof that backups work. Do it on the first working day of each month and
record it in `docs/runbooks/restore-log.md`.

1. **Staging settings** (first time only): `cp deploy/prod.env deploy/staging.env` and change in it:
   `ENV_FILE=deploy/staging.env`, `HTTP_PORT=8081`, `HTTPS_PORT=8444`, `HTTPS=0`,
   `DJANGO_ALLOWED_HOSTS=<server address>`, `S3_PUBLIC_ENDPOINT=http://<server address>:8081`,
   `SMS_BACKEND=console`, `EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend` (staging must never message
   citizens) and add `BACKUP_ENABLED=0` (staging must never write to the off-site store).
2. **Start the clock**, then the empty staging services:
   ```bash
   date
   docker compose $S up -d db redis minio minio-setup clamav
   ```
3. **Database** from the off-site copy (this also proves the off-site copy and the key work):
   ```bash
   docker compose $S run --rm $KEY restore restore-dump --from offsite --replace
   ```
   It prints the rows restored and the newest complaint (should be from yesterday evening).
4. **Photos**: `docker compose $S run --rm restore restore-media`
5. **Application**: `docker compose $S up -d backend worker beat web`
6. **Check**:
   ```bash
   docker compose $S exec backend python manage.py verify_audit_log      # audit chain intact
   docker compose $S exec backend python manage.py shell -c "from apps.complaints.models import Complaint as C; print(C.objects.count())"
   ```
   Open `http://<server>:8081`, sign in as a staff member, open yesterday's complaint and its photo.
7. **Stop the clock** and write a line in `restore-log.md`: date, backup file, minutes taken, rows, problems.
8. **Remove staging** (it holds real personal data): `docker compose $S down -v`

## B. Production lost its database (disk failure, corruption)

1. Tell the team; put the site in maintenance if it is half-working: `docker compose $P stop web backend worker beat`.
2. If the server itself is gone: build a new one (`deploy/README.md`), copy `deploy/*.env` from your secure copy,
   and start `db redis minio minio-setup clamav` only.
3. Choose:
   - **Newest nightly dump** (simple; loses changes since 01:15): `docker compose $P run --rm $KEY restore restore-dump --from offsite --replace`
   - **Up to the last 5–10 minutes**: point-in-time restore (section C) with `--until` = now.
4. `docker compose $P run --rm restore restore-media` if the photos were lost too.
5. `docker compose $P up -d`, then the checks of step A6, and `docker compose $P exec backup backup-now` so a fresh
   backup exists. Write an incident report (`docs/security/incident-response.md` if it was an attack).

## C. Point-in-time restore (undo a mistake, e.g. records deleted at 14:32)

1. Pick the time just **before** the mistake, India time, e.g. `2026-12-05 14:30:00`. Check the audit log or the
   logs in Grafana for the exact time.
2. Stop the application and the database: `docker compose $P stop web backend worker beat backup db`
3. Keep the damaged database (volume name from `docker volume ls | grep pgdata`; the project is named after the
   folder): `docker run --rm -v civic-pulse_pgdata:/from -v /root/pgdata-before-restore:/to alpine cp -a /from/. /to/`
4. Fill the data volume (deletes its contents, which you copied in step 3):
   ```bash
   docker compose $P run --rm --no-deps $KEY restore pitr-prepare --until "2026-12-05 14:30:00" --from local --wipe
   ```
   Use `--from offsite` if the server's backups are lost.
5. `docker compose $P up -d db` and watch `docker compose $P logs -f db` until **"database system is ready to accept
   connections"** after a line like "recovery stopping before commit … time 2026-12-05 14:29:…".
6. Start the rest: `docker compose $P up -d`, run the checks of step A6, then
   `docker compose $P exec db rm -rf /var/lib/postgresql/data/restore_wal` and `docker compose $P exec backup backup-now`.

Practise C in staging before you need it: use `$S` instead of `$P` (after step A5) and a time a few minutes after
the staging restore.

## If something goes wrong

| Message | Meaning |
|---|---|
| `could not decrypt … (wrong key?)` | wrong private key file; each public key in BACKUP_AGE_RECIPIENT has its own private key |
| `already has N tables. Add --replace` | you are restoring over a database with data: check `$S`/`$P`, then add `--replace` |
| `no base backup older than …` | the time is before the oldest base backup kept (3 here, 35 days off-site with `--from offsite`) |
| db log `could not open file … restore_wal/…` then stops early | a WAL file is missing: the restore stops at the last complete point; check `backup-status` |
| `cannot drop … (stop backend, worker and beat first)` | connections are open: stop those services |
