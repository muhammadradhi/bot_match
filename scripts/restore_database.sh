#!/usr/bin/env bash
# Restores a TelMatch PostgreSQL custom-format backup into the Docker Compose db service.
# Usage: ./scripts/restore_database.sh <backup_file> --yes
#
# Safety: refuses to run without explicit confirmation, verifies the backup archive
# first, stops the bot while restoring, and keeps the bot stopped if restore fails.
set -euo pipefail

BACKUP_FILE="${1:-}"
CONFIRM="${2:-}"
COMPOSE_FILE="${COMPOSE_FILE:-deployment/docker-compose.yml}"
ENV_FILE="${ENV_FILE:-.env}"
COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")

if [[ -z "$BACKUP_FILE" || ! -f "$BACKUP_FILE" ]]; then
  echo "Usage: $0 <backup_file> --yes" >&2
  exit 2
fi

if [[ "$CONFIRM" != "--yes" && "${RESTORE_CONFIRM:-}" != "yes" ]]; then
  echo "Refusing to restore without explicit confirmation." >&2
  echo "This replaces data in the configured Compose database." >&2
  echo "Re-run with: $0 \"$BACKUP_FILE\" --yes" >&2
  exit 3
fi

if ! "${COMPOSE[@]}" exec -T db pg_restore --list < "$BACKUP_FILE" > /dev/null; then
  echo "Backup verification failed; aborting restore." >&2
  exit 4
fi

echo "Stopping bot..."
"${COMPOSE[@]}" stop bot

restore() {
  "${COMPOSE[@]}" exec -T db \
    sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
      --clean --if-exists --no-owner --single-transaction --exit-on-error' \
    < "$BACKUP_FILE"
}

if ! restore; then
  echo "Restore failed; the transaction was rolled back." >&2
  echo "Bot remains stopped for safety. Inspect logs before restarting." >&2
  exit 5
fi

echo "Restore complete. Starting bot..."
"${COMPOSE[@]}" start bot
echo "Restore finished. Verify via Admin Bot dashboard and a bot flow."
