#!/usr/bin/env bash
set -eu

ENV_FILE="${ENV_FILE:-.env.production}"
BACKUP_DIR="${BACKUP_DIR:-backups}"
BACKUP_FILE="$BACKUP_DIR/lavajato-$(date -u +%Y%m%dT%H%M%SZ)-$$.dump"

umask 077
mkdir -p "$BACKUP_DIR"
docker compose --env-file "$ENV_FILE" exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$BACKUP_FILE"

if [ ! -s "$BACKUP_FILE" ]; then
  echo "Backup falhou: o arquivo está vazio." >&2
  exit 1
fi

if ! docker compose --env-file "$ENV_FILE" exec -T db pg_restore --list < "$BACKUP_FILE" >/dev/null; then
  echo "Backup falhou: o arquivo não passou na validação." >&2
  exit 1
fi

printf 'Backup criado: %s\n' "$BACKUP_FILE"
