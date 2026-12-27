#!/usr/bin/env bash
set -eu

BACKUP_FILE="${1:?Uso: sh deploy/restore.sh backups/arquivo.dump}"
ENV_FILE="${ENV_FILE:-.env.production}"

if [ ! -f "$BACKUP_FILE" ] || [ ! -s "$BACKUP_FILE" ]; then
  echo "Arquivo de backup ausente ou vazio: $BACKUP_FILE" >&2
  exit 1
fi

docker compose --env-file "$ENV_FILE" exec -T db pg_restore --list < "$BACKUP_FILE" >/dev/null

printf 'Isto substituirá os dados atuais do banco de produção. Continuar? [digite RESTAURAR] '
read -r CONFIRMATION
if [ "$CONFIRMATION" != "RESTAURAR" ]; then
  echo "Restauração cancelada."
  exit 1
fi

docker compose --env-file "$ENV_FILE" exec -T db \
  sh -c 'pg_restore --clean --if-exists --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  < "$BACKUP_FILE"

echo "Restauração concluída."
