#!/bin/sh
# Restore a backup made by the backup service.   Usage: scripts/restore.sh <db-dump-file> [files-archive]
# STOP the backend first (docker compose stop backend web). This REPLACES the current database contents.
set -eu
DUMP="${1:?path to db-*.dump}"; FILES="${2:-}"
echo "About to replace database contents with $DUMP. Type RESTORE to continue:"
read -r ans
[ "$ans" = "RESTORE" ] || { echo aborted; exit 1; }
docker compose cp "$DUMP" db:/tmp/restore.dump
docker compose exec -T db sh -c 'pg_restore --clean --if-exists --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB" /tmp/restore.dump'
if [ -n "$FILES" ]; then
  docker compose run --rm --no-deps -v "$(pwd)/$FILES:/in.tgz:ro" --entrypoint sh backend -c 'tar -xzf /in.tgz -C /data/storage'
fi
echo "Restored. Start the stack:  docker compose up -d"
