# Cyber security incident runbook (CERT-In)

CivicPulse – production phase P7. Follows the CERT-In Directions under section 70B(6) of the IT Act
(28 April 2022). If personal data is involved, also follow [../privacy/breach-response.md](../privacy/breach-response.md).

## 1. The four CERT-In duties and how CivicPulse meets them

| Duty | How | Where |
|---|---|---|
| Report listed incidents to CERT-In **within 6 hours** of noticing them | This runbook, section 3; Point of Contact named below | here |
| Name a **Point of Contact** and send CERT-In its details | Fill in section 2 and send it to CERT-In (info@cert-in.org.in) at go-live | here |
| Keep **logs of all systems for 180 days**, in India, and give them to CERT-In on request | Container logs rotated on the server (`docker-compose.prod.yml`, `x-logging`) and shipped to Loki with 180-day retention (phase P8). The audit log in the database is never deleted. | `docker-compose.prod.yml`, P8 |
| **Synchronise clocks** with NTP of NIC or NPL (or traceable to them) | Server set up as in section 5; containers use the host clock | section 5 |

## 2. Point of Contact (fill in at go-live)

| | Name | Designation | Phone | Email |
|---|---|---|---|---|
| Point of Contact | | | | |
| Deputy | | | | |
| Approver (Commissioner's office) | | | | |

CERT-In reporting: incident@cert-in.org.in · phone 1800-11-4949 · fax 1800-11-6969 · form at www.cert-in.org.in.
(Check these on the CERT-In website at go-live; they occasionally change.)

## 3. When something happens

1. **Note the time** you noticed it. The 6 hours start then.
2. **Is it reportable?** CERT-In lists the incident types (Annexure I of the Directions). For CivicPulse the likely
   ones are: compromise of a server or account, unauthorised access to data, data breach or data leak, website
   defacement or malicious code planted on the site, denial-of-service attack, malware or ransomware on the server,
   phishing aimed at staff, attacks on the database or APIs. **If unsure, report.**
3. **Contain** (same steps as the breach procedure, section 3): deactivate accounts, rotate secrets, take the site
   offline if an attacker is on the server, stop the worker if wrong data is going out. Preserve logs and a database
   copy first.
4. **Report to CERT-In within 6 hours** with what is known: time noticed, what happened, systems affected (CivicPulse
   web server, IP address, domain), what was done so far, the Point of Contact. Send updates as you learn more.
5. If personal data is involved: Data Protection Board and affected people (breach procedure, sections 2 and 5).
6. **Fix, review, update** this runbook (breach procedure, section 6).

## 4. Useful commands (production server)

```
docker compose -f docker-compose.prod.yml ps                       # what is running
docker compose -f docker-compose.prod.yml logs --since 24h web     # Nginx: who requested what
docker compose -f docker-compose.prod.yml logs --since 24h backend # API errors, sign-ins
docker compose -f docker-compose.prod.yml exec backend python manage.py verify_audit_log
docker compose -f docker-compose.prod.yml stop web                 # take the site offline, keep evidence
docker compose -f docker-compose.prod.yml exec db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" > /tmp/evidence.dump'
```

In the app: **Audit Log** (who did what), **Users & Roles** (deactivate signs a person out everywhere),
**Message Outbox** (what was sent to whom).

## 5. Clock synchronisation (server set-up)

Ubuntu server, once:

```
sudo apt install -y chrony
# use NPL's and NIC's time servers
echo "server time.nplindia.org iburst" | sudo tee /etc/chrony/sources.d/india.sources
echo "server samay1.nic.in iburst"     | sudo tee -a /etc/chrony/sources.d/india.sources
sudo systemctl restart chrony
chronyc sources -v        # the India servers should be listed and reachable
timedatectl               # "System clock synchronized: yes"
```

Containers read the host clock, so nothing is needed inside Docker. `/api/health/` shows the server time to compare.

## 6. Logs: what is kept, where

| Log | Contents | Kept |
|---|---|---|
| Audit log (database) | Every sign-in, status change, export, configuration change, privacy action; hash-chained | Permanently |
| Nginx access log (container) | Every request: time, address, path, status | Rotated 1 GB per service; 180 days in Loki (P8) |
| Backend and worker logs (container) | Errors, jobs, SMS sent, audit-chain anchors | As above |
| Message Outbox (database) | SMS and emails sent | 180 days (retention job) |
