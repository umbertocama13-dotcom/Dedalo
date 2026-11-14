#!/bin/sh
# Restores a backup written by docker/backup.sh, REPLACING the current database content.
# From the repository root:  sh docker/restore.sh backups/dedalo-<date>-<time>.sql
set -eu

# The compose command can be overridden (another env file or project name), e.g. for tests:
#   DEDALO_COMPOSE="docker compose -p prova --env-file /tmp/prova.env" sh docker/backup.sh
COMPOSE="${DEDALO_COMPOSE:-docker compose --env-file docker/.env}"

if [ "$#" -ne 1 ] || [ ! -f "$1" ]; then
  echo "Usage: sh docker/restore.sh backups/dedalo-<date>-<time>.sql" >&2
  exit 1
fi
printf "The current Dedalo database will be REPLACED by %s. Type YES to continue: " "$1"
read -r answer
[ "$answer" = "YES" ] || { echo "Cancelled."; exit 1; }

# The backend is stopped so nobody writes while the data is replaced.
$COMPOSE stop backend
$COMPOSE exec -T db sh -c \
  'exec mysql --default-character-set=utf8mb4 -u root -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE"' < "$1"
# At start the backend runs migrate.py: an older backup is brought to the current schema.
$COMPOSE start backend
echo "Restored $1"
