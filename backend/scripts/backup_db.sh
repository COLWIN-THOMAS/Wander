#!/bin/sh
# Back up the database to a compressed file, keeping the last 14.
#   DATABASE_URL=... backend/scripts/backup_db.sh [folder]
# Restore one with:  pg_restore --clean --if-exists --no-owner -d "$DATABASE_URL" <file>
# On Neon, also turn on point-in-time restore (Project settings -> Storage -> History retention).
set -eu
: "${DATABASE_URL:?set DATABASE_URL}"
# Homebrew installs Postgres "keg-only": use its tools when they aren't on PATH
for d in /opt/homebrew/opt/postgresql@18/bin /usr/local/opt/postgresql@18/bin; do
  command -v pg_dump > /dev/null 2>&1 || { [ -x "$d/pg_dump" ] && PATH="$d:$PATH"; }
done
DIR="${1:-$(dirname "$0")/../backups}"
mkdir -p "$DIR"
STAMP=$(date -u +%Y%m%d-%H%M%S)
FILE="$DIR/wander-$STAMP.dump"
pg_dump --format=custom --no-owner --no-privileges --file="$FILE" "$DATABASE_URL"
pg_restore --list "$FILE" > /dev/null   # fail loudly if the file isn't a readable backup
echo "backup written: $FILE ($(du -h "$FILE" | cut -f1))"
# keep the newest 14
ls -1t "$DIR"/wander-*.dump 2>/dev/null | tail -n +15 | while read -r old; do rm -f -- "$old"; done
