# Runbook: rotate secrets (passwords, keys, tokens)

**When**
- Every year in January, as routine.
- At once when someone who knew a secret leaves the team.
- At once when a secret may have leaked: pasted into a chat, committed to git, a laptop lost, or a server
  compromise. A leak is also a security incident: follow [../security/incident-response.md](../security/incident-response.md)
  at the same time.

**Rules**
- Make new values on the server and never type them anywhere else:
  `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`
- Edit the file with `nano deploy/prod.env` (or `backup.env`, `monitoring.env`), and update the team's offline
  password manager.
- Record each rotation in the table at the end of this page: date, which secret, who, why. **Never record the value.**

`$P` is the Compose shorthand from [README.md](README.md). After changing a value, the containers that use it must be
re-created (a plain restart keeps the old value): `docker compose $P up -d --force-recreate <services>`.

| Secret | File and name | Re-create | What users notice |
|---|---|---|---|
| Django secret key | prod.env `DJANGO_SECRET_KEY` | backend worker beat | nothing (routine) / must sign in again (leak) |
| Database password | prod.env `POSTGRES_PASSWORD` | backend worker beat backup | about 1 minute of errors |
| Photo storage | prod.env `MINIO_ROOT_PASSWORD` = `S3_SECRET_KEY` | minio minio-setup backend worker beat backup | photos briefly fail to load |
| Email password | prod.env `EMAIL_HOST_PASSWORD` | backend worker beat | nothing |
| SMS gateway key | prod.env `MSG91_AUTH_KEY` / `FAST2SMS_API_KEY` | backend worker beat | nothing |
| Metrics token | prod.env `METRICS_TOKEN` and `deploy/monitoring/metrics_token` | backend prometheus | nothing |
| DigiLocker secret | prod.env `DIGILOCKER_CLIENT_SECRET` | backend | nothing |
| Grafana admin | monitoring.env `GF_SECURITY_ADMIN_PASSWORD` | – (see below) | team signs in to Grafana again |
| GlitchTip | monitoring.env `SECRET_KEY`, `POSTGRES_PASSWORD`, `DATABASE_URL` | the glitchtip services | team signs in to GlitchTip again |
| Backup encryption key | backup.env `BACKUP_AGE_RECIPIENT` (+ private key off the server) | backup | nothing |
| HTTPS certificate key | `deploy/certbot/conf` | web | nothing |
| Emergency admin | the sealed envelope | – | – |

## Django secret key

It signs short-lived values (the second sign-in step, the SMS code cookie) and protects the stored recovery codes.
Sessions and setup links do not depend on it.

**Routine** (no leak). The old key keeps working for 30 days, so nobody notices:
1. In `deploy/prod.env`, put the current value in a new line
   `DJANGO_SECRET_KEY_FALLBACKS=<current value>`. If a fallback line already exists, replace it; one old key is
   enough.
2. Set `DJANGO_SECRET_KEY=<new value>`.
3. `docker compose $P up -d --force-recreate backend worker beat`
4. Put a reminder in the team calendar for 30 days later: remove the `DJANGO_SECRET_KEY_FALLBACKS` line and
   re-create the same three services.

**Leaked.** The old key must stop working now:
1. Set the new key, and **no** fallback line. Re-create backend, worker and beat.
2. Sign everyone out:
   ```bash
   docker compose $P exec backend python manage.py shell -c "from apps.accounts import sessions; from apps.accounts.models import User; [sessions.end_all(u, 'secret key rotated') for u in User.objects.filter(is_active=True)]"
   ```
3. Printed recovery codes no longer work. Ask every staff member to make new ones: Account → Recovery codes → Make
   new codes. The emergency admin's codes too (last section).

## Database password

The database keeps its own copy of the password, so change it there first:

```bash
docker compose $P exec db psql -U civicpulse -d civicpulse
\password civicpulse            -- type the new value twice
\q
```

Then set the same value as `POSTGRES_PASSWORD` in `deploy/prod.env` and at once:
`docker compose $P up -d --force-recreate backend worker beat backup`. Requests fail during the minute between the
two steps, so do this outside office hours. Check: `curl -fsS https://<your domain>/api/health/` shows
`"database": "ok"`.

GlitchTip's database works the same way: `docker compose $P exec glitchtip-db psql -U glitchtip`, `\password glitchtip`,
then put the value in `POSTGRES_PASSWORD` **and** inside `DATABASE_URL` in `deploy/monitoring.env`.

## Photo storage (MinIO)

1. Set the same new value in both `MINIO_ROOT_PASSWORD` and `S3_SECRET_KEY` in `deploy/prod.env`.
2. `docker compose $P up -d --force-recreate minio minio-setup backend worker beat backup`
3. Check: open a complaint with a photo. Run `docker compose $P exec backup backup-status` after the next night's
   media sync.

## Email, SMS gateway, DigiLocker, metrics token

- **Email** (Gmail app password): make a new app password in the Google account, put it in `EMAIL_HOST_PASSWORD`,
  re-create backend, worker and beat, check that a test email arrives (Users & Roles → Setup link to yourself). Then
  **delete the old app password** in Google.
- **SMS gateway:** make a new key in the gateway's panel (MSG91 or Fast2SMS), set it, re-create backend, worker and
  beat, sign in with a citizen test number, then delete the old key in the panel.
- **DigiLocker:** request a new client secret in the DigiLocker partner portal, set `DIGILOCKER_CLIENT_SECRET`,
  re-create backend.
- **Metrics token:** put the new value in `METRICS_TOKEN` and, alone on one line, in `deploy/monitoring/metrics_token`.
  Then `docker compose $P up -d --force-recreate backend prometheus`. In Grafana the API's graphs must continue
  within a minute; if not, the `ApiMetricsMissing` alert fires after 5 minutes.

## Grafana and GlitchTip

- **Grafana** reads `GF_SECURITY_ADMIN_PASSWORD` only on its very first start. Change it in Grafana itself, then
  put the same value in `deploy/monitoring.env` so a rebuilt Grafana gets it too:
  ```bash
  docker compose $P exec grafana grafana cli admin reset-admin-password '<new value>'
  ```
- **GlitchTip:** set a new `SECRET_KEY` in `deploy/monitoring.env`, then
  `docker compose $P up -d --force-recreate $(docker compose $P config --services | grep glitchtip)`.

## Backup encryption key

Backups are encrypted to a public key. Only the matching private key, kept **off the server**, can read them.

1. Make a new key pair on your own computer (as in `deploy/backup/README.md`):
   `docker compose $P run --rm --no-deps restore age-keygen`. Save the private key (`AGE-SECRET-KEY-1…`) in the
   password manager and on paper in the sealed envelope.
2. Put the new public key (`age1…`) in `BACKUP_AGE_RECIPIENT` in `deploy/backup.env`, then
   `docker compose $P up -d --force-recreate backup` and `docker compose $P exec backup backup-now`.
3. **Keep the old private key for 35 days** (`BACKUP_OFFSITE_DAYS`): older backups can only be opened with it.
   Write the date it may be destroyed in the table below.
4. Prove the new key works: do the drill in [restore.md](restore.md), section A, with the new private key.

## HTTPS certificate key (only if the server was compromised)

```bash
docker compose $P run --rm certbot renew --force-renewal
docker compose $P exec web nginx -s reload
```

## Emergency administrator (break-glass)

After the envelope was opened, or with the yearly rotation: run the command again. It sets a new password,
authenticator key and recovery codes, and prints them once. Print them, seal a new envelope, give it to the HoD, and
shred the old one.

```bash
docker compose $P exec backend python manage.py create_break_glass --email <the emergency account's email>
```

## Rotation log

| Date | Secret | By | Reason | Old value destroyed on |
|---|---|---|---|---|
| | | | | |
