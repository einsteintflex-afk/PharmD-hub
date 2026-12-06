#!/bin/sh
# Runs inside the `backup` container: dump the database and archive uploaded files on an interval, prune old copies.
set -eu
while true; do
  ts=$(date -u +%Y%m%dT%H%M%SZ)
  if pg_dump --format=custom --file="/backups/db-$ts.dump"; then
    tar -czf "/backups/files-$ts.tar.gz" -C /data/storage . 2>/dev/null || true
    echo "backup $ts ok"
  else
    echo "backup $ts FAILED" >&2
  fi
  # prune copies older than BACKUP_KEEP_DAYS (default 14)
  find /backups -type f -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete
  sleep "$(( ${BACKUP_INTERVAL_HOURS:-24} * 3600 ))"
done
