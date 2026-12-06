# Backups (production phase P8)

| What | When | Kept on the server | Kept off-site |
|---|---|---|---|
| WAL (every change to the database), gzipped | at least every 5 min (`archive_timeout`), shipped every 5 min | 4 days | 35 days |
| Database dump (`pg_dump -Fc`, PostGIS included) | nightly 01:15 | 7 nightly + 4 Sunday | 35 days |
| Base backup (`pg_basebackup`) for point-in-time restore | nightly 01:15 | 3 | 35 days |
| Photos (MinIO bucket), mirrored | nightly | (live bucket) | mirror; removed files kept 35 days |
| Test restore of the dump into a scratch database | Sundays (and `backup-now`) | — | — |

- **Encrypted**: every database file is encrypted with [age](https://age-encryption.org) to a *public* key before it
  is written. The private key never touches the server, so a stolen disk or off-site copy reveals nothing.
- **Service level**: no more than 15 minutes of data lost (WAL ships every 5 minutes); a full restore of the
  database and photos in under 1 hour (measured in the drill, `docs/runbooks/restore-log.md`).
- **Watched**: the backup container writes `civicpulse_backup_*` metrics; alerts BackupFailed, BackupMissing,
  WalShippingStopped, RestoreCheckOverdue and BackupsNotRunning go to the team (`deploy/monitoring/alerts.yml`).
- **DPDP**: off-site copies are deleted after 35 days, so data erased on request is gone from backups within 35 days
  (stated in the privacy notice).

## Set up on the server (once)

```bash
cp deploy/backup.env.example deploy/backup.env
# make the key pair ON YOUR OWN COMPUTER (same command there), keep the AGE-SECRET-KEY line safe, copy the age1... line:
docker compose -f docker-compose.prod.yml -f docker-compose.backup.yml run --rm --no-deps restore age-keygen
nano deploy/backup.env          # BACKUP_AGE_RECIPIENT=age1...   and a real OFFSITE_REMOTE (another machine)

# from now on start production with all three files (or put COMPOSE_FILE in .env, see below)
docker compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml -f docker-compose.backup.yml up -d --build
docker compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml -f docker-compose.backup.yml exec backup backup-now
docker compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml -f docker-compose.backup.yml exec backup backup-status
```

A `.env` file next to the compose files on the server saves typing:
`COMPOSE_FILE=docker-compose.prod.yml:docker-compose.monitoring.yml:docker-compose.backup.yml`
(then plain `docker compose up -d`, `docker compose exec backup backup-status`).

The database restarts once when WAL archiving is first switched on.

## Try it on your laptop (development stack)

```powershell
Copy-Item deploy\backup.env.example deploy\backup.env
# in deploy\backup.env: remove the # in front of the two S3_ lines at the bottom
$env:ENV_FILE = ".env"
$f = "-f","docker-compose.yml","-f","docker-compose.backup.yml"
docker compose @f run --rm --no-deps restore age-keygen          # copy the age1... line into BACKUP_AGE_RECIPIENT
#   save the AGE-SECRET-KEY-1... line into C:\civicpulse-keys\age.key (outside the project folder)
docker compose @f up -d --build                                   # db restarts with WAL archiving; backup starts
docker compose @f exec backup backup-now                          # dump + base backup + test restore + off-site
docker compose @f exec backup backup-status
dir backups-offsite\db\daily                                      # the "off-site" copy (a folder here)

# restore the newest off-site dump into a SEPARATE database, next to your dev data
docker compose @f run --rm -e POSTGRES_DB=civicpulse_restored -v C:\civicpulse-keys\age.key:/keys/age.key:ro restore restore-dump --from offsite
```

## Restore

Follow `docs/runbooks/restore.md`: restore into staging (the monthly drill), restore production after data loss,
or point-in-time restore to just before a mistake.

## Files

`Dockerfile` (PostgreSQL 16 client + age + rclone), `lib/common.sh`, `bin/backup-entrypoint` (schedule),
`bin/backup-nightly`, `bin/backup-wal`, `bin/backup-now`, `bin/backup-status`, `bin/restore-dump`,
`bin/restore-media`, `bin/pitr-prepare`.
