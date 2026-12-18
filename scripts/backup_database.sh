#!/usr/bin/env bash
# Backs up the TelMatch PostgreSQL database from the Docker Compose db service.
# Usage: ./scripts/backup_database.sh [output_directory]
set -euo pipefail

OUTPUT_DIR="${1:-backups}"
COMPOSE_FILE="${COMPOSE_FILE:-deployment/docker-compose.yml}"
ENV_FILE="${ENV_FILE:-.env}"
COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")

mkdir -p "$OUTPUT_DIR"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUTPUT_FILE="${OUTPUT_DIR}/telmatch_${TIMESTAMP}.dump"
TMP_FILE="${OUTPUT_FILE}.tmp"

cleanup() {
  rm -f "$TMP_FILE"
}
trap cleanup EXIT

"${COMPOSE[@]}" exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner' > "$TMP_FILE"

if ! "${COMPOSE[@]}" exec -T db pg_restore --list < "$TMP_FILE" > /dev/null; then
  echo "Backup verification failed; removing incomplete file." >&2
  exit 1
fi

mv "$TMP_FILE" "$OUTPUT_FILE"
chmod 600 "$OUTPUT_FILE"
echo "Backup written and verified: $OUTPUT_FILE"
