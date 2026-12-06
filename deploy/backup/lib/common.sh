#!/bin/bash
# Shared settings and helpers for the backup scripts (phase P8).
set -uo pipefail
[ -f /run/backup.env ] && . /run/backup.env   # cron jobs start with an empty environment

export PGHOST="${PGHOST:-127.0.0.1}" PGPORT="${POSTGRES_PORT:-5432}"
export PGUSER="${POSTGRES_USER:?POSTGRES_USER is not set}" PGPASSWORD="${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is not set}"
export PGDATABASE="${POSTGRES_DB:?POSTGRES_DB is not set}"

BACKUPS="${BACKUP_DIR:-/backups}"
WAL_SRC="${WAL_ARCHIVE_DIR:-/wal-archive}"
STATE=$BACKUPS/state
TEXTFILE="${TEXTFILE_DIR:-/textfile}"
OFFSITE="${OFFSITE_REMOTE:-}"              # e.g. offsite:civicpulse (rclone remote:path); empty = no off-site copy
KEEP_DAILY="${BACKUP_KEEP_DAILY:-7}"       # local nightly dumps
KEEP_WEEKLY="${BACKUP_KEEP_WEEKLY:-4}"     # local Sunday dumps
KEEP_BASE="${BACKUP_KEEP_BASE:-3}"         # local base backups (point-in-time restore starts from one)
OFFSITE_DAYS="${BACKUP_OFFSITE_DAYS:-35}"  # everything off-site is deleted after this many days (DPDP: not forever)
BUCKET="${S3_BUCKET:-civicpulse-media}"
mkdir -p "$BACKUPS"/{daily,weekly,base,wal} "$STATE"

# MinIO (the photo store) as an rclone remote called "minio"
export RCLONE_CONFIG_MINIO_TYPE=s3 RCLONE_CONFIG_MINIO_PROVIDER=Minio
export RCLONE_CONFIG_MINIO_ENDPOINT="${S3_ENDPOINT:-http://minio:9000}"
export RCLONE_CONFIG_MINIO_ACCESS_KEY_ID="${S3_ACCESS_KEY:-}" RCLONE_CONFIG_MINIO_SECRET_ACCESS_KEY="${S3_SECRET_KEY:-}"

# one JSON line, like the API's logs, so Loki can filter level="error"
log() {
  local level=$1 msg=$2; shift 2
  local extra=""
  while [ $# -ge 2 ]; do extra="$extra,\"$1\":\"$2\""; shift 2; done
  printf '{"time":"%s","level":"%s","logger":"backup","msg":"%s"%s}\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%S.000Z)" "$level" "$msg" "$extra"
}

die() { log error "$*"; exit 1; }

size_of() { stat -c %s "$1" 2>/dev/null || echo 0; }

# age recipients: BACKUP_AGE_RECIPIENT holds one or more public keys (age1...), separated by spaces or commas
encrypt() {  # encrypt <in> <out>
  local args=() r
  for r in ${BACKUP_AGE_RECIPIENT//,/ }; do args+=(-r "$r"); done
  [ ${#args[@]} -gt 0 ] || { log error "BACKUP_AGE_RECIPIENT is empty: refusing to keep unencrypted backups"; return 1; }
  age "${args[@]}" -o "$2.part" "$1" && mv "$2.part" "$2"
}

decrypt() {  # decrypt <in> <out>   (needs the private key: AGE_KEY_FILE, default /keys/age.key)
  local key="${AGE_KEY_FILE:-/keys/age.key}"
  [ -f "$key" ] || die "private key not found at $key (mount it with -v <path-to-key>:/keys/age.key:ro)"
  age -d -i "$key" -o "$2" "$1"
}

# ---- metrics for Prometheus (node-exporter reads $TEXTFILE/backup.prom)
# state file per kind: "<last_run> <status 1|0> <size> <last_success>"
record() {  # record <kind> <1|0> [size]
  local kind=$1 ok=$2 size=${3:-0} now prev_success=0
  now=$(date +%s)
  [ -f "$STATE/$kind" ] && prev_success=$(awk '{print $4}' "$STATE/$kind")
  [ "$ok" = 1 ] && prev_success=$now
  echo "$now $ok $size $prev_success" > "$STATE/$kind"
  render_metrics
}

render_metrics() {
  [ -d "$TEXTFILE" ] || return 0
  local tmp="$TEXTFILE/.backup.prom.$$" f kind
  {
    echo "# HELP civicpulse_backup_last_run_timestamp_seconds When each backup step last ran."
    echo "# TYPE civicpulse_backup_last_run_timestamp_seconds gauge"
    for f in "$STATE"/*; do [ -f "$f" ] || continue; kind=$(basename "$f")
      awk -v k="$kind" '{printf "civicpulse_backup_last_run_timestamp_seconds{kind=\"%s\"} %s\n", k, $1}' "$f"; done
    echo "# HELP civicpulse_backup_ok 1 if the step's last run worked, 0 if it failed."
    echo "# TYPE civicpulse_backup_ok gauge"
    for f in "$STATE"/*; do [ -f "$f" ] || continue; kind=$(basename "$f")
      awk -v k="$kind" '{printf "civicpulse_backup_ok{kind=\"%s\"} %s\n", k, $2}' "$f"; done
    echo "# HELP civicpulse_backup_size_bytes Size of the newest file of each step (WAL: files shipped)."
    echo "# TYPE civicpulse_backup_size_bytes gauge"
    for f in "$STATE"/*; do [ -f "$f" ] || continue; kind=$(basename "$f")
      awk -v k="$kind" '{printf "civicpulse_backup_size_bytes{kind=\"%s\"} %s\n", k, $3}' "$f"; done
    echo "# HELP civicpulse_backup_last_success_timestamp_seconds When each backup step last worked."
    echo "# TYPE civicpulse_backup_last_success_timestamp_seconds gauge"
    for f in "$STATE"/*; do [ -f "$f" ] || continue; kind=$(basename "$f")
      awk -v k="$kind" '$4 > 0 {printf "civicpulse_backup_last_success_timestamp_seconds{kind=\"%s\"} %s\n", k, $4}' "$f"; done
  } > "$tmp" && mv "$tmp" "$TEXTFILE/backup.prom"
}

offsite_on() {
  if [ -z "$OFFSITE" ]; then
    log warning "OFFSITE_REMOTE is not set: backups stay on this server only"
    return 1
  fi
}
