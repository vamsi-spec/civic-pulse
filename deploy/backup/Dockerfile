# Backup and restore tools (production phase P8). Same PostgreSQL 16 + PostGIS client as the database, plus:
#   age (encryption to a public key), rclone (off-site copies, MinIO), GNU date/find.
# Backup entrypoint writes /run/backup.env, crontabs, and runs crond as root for pgdata/backup volumes
FROM postgis/postgis:16-3.4-alpine
RUN apk add --no-cache bash coreutils findutils tzdata age rclone
COPY lib/ /usr/local/lib/backup/
COPY bin/ /usr/local/bin/
# scripts edited on Windows may have CRLF line endings
RUN sed -i 's/\r$//' /usr/local/lib/backup/* /usr/local/bin/backup-* /usr/local/bin/restore-* /usr/local/bin/pitr-* \
    && chmod +x /usr/local/bin/backup-* /usr/local/bin/restore-* /usr/local/bin/pitr-*
ENV TZ=Asia/Kolkata
ENTRYPOINT ["/usr/local/bin/backup-entrypoint"]
CMD ["cron"]
