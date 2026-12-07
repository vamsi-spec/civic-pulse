# Runbook: roll back a release

Roll back when, after a deploy, a main journey is broken (sign-in, submitting a complaint, the officer's list, the
field app) or more than 5% of requests fail for 10 minutes, and the cause is not a one-line settings fix. Roll back
first, investigate afterwards.

`$P` is the Compose shorthand from [README.md](README.md). `deploy/previous-release` holds the version that ran before
the deploy (written by [deploy.md](deploy.md), step 2).

```bash
PREV=$(cat deploy/previous-release)      # e.g. v1.3.2
NEW=$(git describe --tags --always)       # the broken release
echo "$(date -Is) ROLLBACK $NEW -> $PREV by $USER" >> deploy/releases.log
git diff --name-only $PREV $NEW -- 'backend/apps/*/migrations/*.py'      # which case below?
```

## Case A: the release had no new migrations (the last command printed nothing). About 10 minutes.

```bash
git checkout $PREV
sed -i "s/^APP_VERSION=.*/APP_VERSION=$PREV/" deploy/prod.env
docker compose $P build backend web
docker compose $P up -d
docker compose $P ps                      # backend "healthy"
```

Then do the checks in [deploy.md](deploy.md) ("Check").

## Case B: new migrations that only add things (new tables, or new columns that may be empty). About 10 minutes.

The old code ignores the extra tables and columns, so do exactly case A and leave the database as it is. The next
release will find its migrations already applied.

## Case C: migrations that change or remove existing data or columns. 20–60 minutes.

The old code would fail against the new database, so the database goes back first, **while the new code is still
installed** (only the new code knows how to undo its own migrations).

1. Stop the site from changing data: `docker compose $P stop web worker beat`
2. For each app in the list printed above, find its last migration in the old release and migrate back to it:
   ```bash
   git ls-tree --name-only $PREV backend/apps/complaints/migrations/ | grep -E '/[0-9]{4}_' | tail -1
   # e.g. backend/apps/complaints/migrations/0012_note_visibility.py  ->  name 0012_note_visibility
   docker compose $P exec backend python manage.py migrate complaints 0012_note_visibility
   ```
   Repeat for every app. `python manage.py showmigrations <app>` shows where each app stands.
3. Then case A (check out `$PREV`, build, start), and the checks.

If a migration cannot be undone (Django says "irreversible"), or data was already damaged by the broken release:
restore the database to the moment just before the deploy (the time you wrote down in deploy step 3). That is
[restore.md](restore.md), section C (point-in-time restore). Anything citizens submitted after that moment must then be
entered again from the outbox and audit log, so tell the commissioner's office before you start.

## Afterwards

1. `echo "$(date -Is) ROLLED BACK to $PREV by $USER" >> deploy/releases.log`
2. Tell the team and department heads what happened and that the old version is running.
3. Write a short incident note (template in [incident.md](incident.md)): what broke, why tests did not catch it, which
   test now covers it.
4. Fix on `main`, make a new release (`v1.4.1`), deploy it normally. Never "fix it live" on the server.
