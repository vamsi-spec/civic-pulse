# Deploying CivicPulse (phase B8.3)

One server runs four containers:

```
Browser ──HTTPS──▶ web (Nginx) ──┬─ /            React build (live mode)
                                 ├─ /static/ /media/  files from shared volumes
                                 └─ /api/ /admin/ ──▶ backend (Gunicorn + Django) ──▶ db (PostgreSQL 16)
                                                      worker (scheduled jobs)  ───────▶ db
```

## What you need

* A Linux server or cloud VM with 2 CPU cores, 4 GB RAM and 20 GB disk (Ubuntu 22.04/24.04 is fine).
  A college server works too; it must be reachable from the internet on ports 80 and 443 for HTTPS.
* A domain name pointing at the server's public IP (an `A` record). A free subdomain from
  [DuckDNS](https://www.duckdns.org) is enough for a project demo.
* Docker Engine with the Compose plugin: `curl -fsSL https://get.docker.com | sh`

## 1. First start (plain HTTP)

```bash
git clone <your repository> civic-pulse && cd civic-pulse
cp deploy/prod.env.example deploy/prod.env
nano deploy/prod.env                       # change every value under a CHANGE line; keep HTTPS=0 for now
docker compose -f docker-compose.prod.yml --env-file deploy/prod.env up -d --build
docker compose -f docker-compose.prod.yml ps        # backend should become "healthy"
```

`APP_MODE=production` (the default here) switches every demo tool off: no demo clock, no shared demo password,
`seed_demo`, `load_test` and "reset demo" refuse to run, and the website is built without demo badges, role switcher
or demo data files.

Load the city's master data (wards, departments, categories, staff; see `backend/master_data/README.md`) and create
the first administrator:

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py import_master_data            # report
docker compose -f docker-compose.prod.yml exec backend python manage.py import_master_data --commit   # apply
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

Sign in at `http://<your domain>` with that administrator. Staff added on the Users & Roles page, or imported
from `staff.csv`, get an emailed setup link (valid 72 hours) to choose their own password; the admin can send a new
one with **Setup link**.

### A separate demo environment (synthetic data)

For reviews and presentations run the demo as its own stack next to production: own containers, database and files,
on port 8080, so it can never touch production data.

```bash
cp deploy/demo.env.example deploy/demo.env && nano deploy/demo.env
docker compose -p civicpulse-demo -f docker-compose.prod.yml --env-file deploy/demo.env up -d --build
docker compose -p civicpulse-demo -f docker-compose.prod.yml --env-file deploy/demo.env exec backend python manage.py seed_demo
docker compose -p civicpulse-demo -f docker-compose.prod.yml --env-file deploy/demo.env exec backend python manage.py run_job all
```

Open `http://<server>:8080` and sign in with the demo accounts (`demo.admin@civicpulse.in` and so on, password
`DEMO_PASSWORD`).

## 2. Switch on HTTPS (Let's Encrypt)

With the site answering on port 80:

```bash
docker compose -f docker-compose.prod.yml --env-file deploy/prod.env run --rm certbot certonly --webroot -w /var/www/certbot \
  -d <your domain> --email <your email> --agree-tos --no-eff-email
```

Then set `HTTPS=1` in `deploy/prod.env` and restart:

```bash
docker compose -f docker-compose.prod.yml --env-file deploy/prod.env up -d --force-recreate backend worker web
docker compose -f docker-compose.prod.yml logs web | grep civicpulse     # "HTTPS for <your domain>"
```

`http://` now redirects to `https://`. Certificates last 90 days. Renew with a weekly cron job (`crontab -e`):

```
0 3 * * 1 cd /home/ubuntu/civic-pulse && docker compose -f docker-compose.prod.yml --env-file deploy/prod.env run --rm certbot renew -q && docker compose -f docker-compose.prod.yml exec web nginx -s reload
```

## 3. Day to day

For anything beyond this table (deploying a release, rolling back, restoring, rotating secrets, handling an alert,
adding a ward or department) follow the runbooks in [`docs/runbooks/`](../docs/runbooks/README.md).


| Task | Command (add `-f docker-compose.prod.yml --env-file deploy/prod.env` after `docker compose`) |
|---|---|
| See logs | `docker compose logs -f backend worker web` |
| Update to the latest code | `git pull && docker compose up -d --build` |
| Reset the demo data (demo environment only) | `docker compose -p civicpulse-demo … exec backend python manage.py seed_demo --reset` |
| Back up the database | `docker compose exec db pg_dump -U civicpulse civicpulse > backup_$(date +%F).sql` |
| Restore a backup | `docker compose exec -T db psql -U civicpulse civicpulse < backup.sql` |
| Create an admin account | `docker compose exec backend python manage.py createsuperuser` |
| Stop everything | `docker compose down` (data stays in the volumes; `down -v` deletes it) |

## Trying the production build on your laptop

In `deploy/prod.env` set `DOMAIN=localhost`, `DJANGO_ALLOWED_HOSTS=localhost` and `HTTPS=0`, stop the development
stack (`docker compose down`), then start the production one as above and open http://localhost.

## Security notes

* The database has no published port; only the other containers can reach it.
* `DEBUG` is off, the secret key and allowed hosts must be set (the backend refuses to start otherwise).
* Change `DEMO_PASSWORD` before sharing the link: anyone with it can sign in as an admin.
* Swagger (`/api/docs/`) stays public so examiners can browse the API; it shows no data without a login.
