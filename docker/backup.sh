#!/bin/sh
# Backup of the Dedalo database of the server install (MySQL in docker compose).
# From the repository root:  sh docker/backup.sh
# Writes backups/dedalo-<date>-<time>.sql. Keep copies OUTSIDE this server too.
set -eu

# The compose command can be overridden (another env file or project name), e.g. for tests:
#   DEDALO_COMPOSE="docker compose -p prova --env-file /tmp/prova.env" sh docker/backup.sh
COMPOSE="${DEDALO_COMPOSE:-docker compose --env-file docker/.env}"

mkdir -p backups
target="backups/dedalo-$(date +%Y%m%d-%H%M%S).sql"
# --single-transaction: a consistent copy without stopping Dedalo (InnoDB tables).
# The password is read inside the container, so it never appears in the host's process list.
$COMPOSE exec -T db sh -c \
  'exec mysqldump --single-transaction --default-character-set=utf8mb4 -u root -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE"' \
  > "$target"
echo "Backup written to $target"
