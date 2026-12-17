#!/usr/bin/env bash
# ==============================================================================
# backup-and-restore.sh — Respaldo privado en S3 y prueba de recuperación (P11)
# Variables requeridas: PG_HOST, PG_DATABASE, PG_MIGRATOR_USER, PGPASSWORD,
#                       BACKUPS_BUCKET (opcional si se prueba solo localmente).
# ==============================================================================
set -euo pipefail
umask 077

MODE="${1:-backup-and-restore}"
if [[ "$MODE" != "backup-only" && "$MODE" != "backup-and-restore" ]]; then
  echo "Uso: $0 [backup-only|backup-and-restore]" >&2
  exit 2
fi

: "${PG_HOST:?Define PG_HOST}"
: "${PG_DATABASE:?Define PG_DATABASE}"
: "${PG_MIGRATOR_USER:?Define PG_MIGRATOR_USER}"
: "${PGPASSWORD:?Define PGPASSWORD con la contraseña de PG_MIGRATOR_USER}"

if [[ "$MODE" == "backup-only" && -z "${BACKUPS_BUCKET:-}" ]]; then
  echo "BACKUPS_BUCKET es obligatorio en modo backup-only." >&2
  exit 2
fi

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
mkdir -p "$BACKUP_DIR"

BACKUP_FILE="${BACKUP_DIR}/medistock_${TIMESTAMP}.sql"
SSL_OPTS="sslmode=${PG_SSL_MODE:-verify-full}"
if [ -n "${PG_SSL_ROOT_CERT:-}" ] && [ -f "${PG_SSL_ROOT_CERT}" ]; then
  SSL_OPTS="${SSL_OPTS} sslrootcert=${PG_SSL_ROOT_CERT}"
fi

echo "[1/5] Generando respaldo lógico de ${PG_DATABASE}..."
pg_dump "host=${PG_HOST} port=${PG_PORT:-5432} dbname=${PG_DATABASE} user=${PG_MIGRATOR_USER} ${SSL_OPTS}" \
  --no-owner --no-privileges --clean --if-exists > "$BACKUP_FILE"

if [ -n "${BACKUPS_BUCKET:-}" ]; then
  echo "[2/5] Subiendo respaldo cifrado (SSE-AES256) al bucket privado S3..."
  aws s3 cp "$BACKUP_FILE" "s3://${BACKUPS_BUCKET}/postgres/medistock_${TIMESTAMP}.sql" --sse AES256
  S3_BACKUP_URI="s3://${BACKUPS_BUCKET}/postgres/medistock_${TIMESTAMP}.sql"
  if [[ "$MODE" == "backup-only" ]]; then
    echo "Respaldo creado y subido: ${S3_BACKUP_URI}"
    exit 0
  fi
  aws s3 cp "s3://${BACKUPS_BUCKET}/postgres/medistock_${TIMESTAMP}.sql" "${BACKUP_FILE}.restored"
  RESTORE_SRC="${BACKUP_FILE}.restored"
else
  echo "[2/5] BACKUPS_BUCKET no definido; usando respaldo local para prueba de restauración."
  RESTORE_SRC="$BACKUP_FILE"
fi

TEMP_DB="medistock_restore_test_${TIMESTAMP,,}"
ADMIN_USER="${PG_ADMIN_USER:-${PG_MIGRATOR_USER}}"
ADMIN_PASSWORD="${PG_ADMIN_PASSWORD:-${PGPASSWORD}}"
echo "[3/5] Creando base de datos temporal '${TEMP_DB}'..."
PGPASSWORD="${ADMIN_PASSWORD}" psql "host=${PG_HOST} port=${PG_PORT:-5432} dbname=postgres user=${ADMIN_USER} ${SSL_OPTS}" \
  -c "CREATE DATABASE ${TEMP_DB} OWNER ${PG_MIGRATOR_USER};"

echo "[4/5] Restaurando respaldo en '${TEMP_DB}'..."
psql "host=${PG_HOST} port=${PG_PORT:-5432} dbname=${TEMP_DB} user=${PG_MIGRATOR_USER} ${SSL_OPTS}" \
  -v ON_ERROR_STOP=1 -f "$RESTORE_SRC" >/dev/null

echo "[5/5] Comparando registro de muestra entre origen y entorno temporal..."
echo "--- ORIGINAL ---"
psql "host=${PG_HOST} port=${PG_PORT:-5432} dbname=${PG_DATABASE} user=${PG_MIGRATOR_USER} ${SSL_OPTS}" \
  -c "SELECT id, org_id, codigo, nombre, stock_actual FROM insumos ORDER BY id LIMIT 3;"
echo "--- RESTAURADO ---"
psql "host=${PG_HOST} port=${PG_PORT:-5432} dbname=${TEMP_DB} user=${PG_MIGRATOR_USER} ${SSL_OPTS}" \
  -c "SELECT id, org_id, codigo, nombre, stock_actual FROM insumos ORDER BY id LIMIT 3;"

echo "Limpiando base temporal '${TEMP_DB}'..."
PGPASSWORD="${ADMIN_PASSWORD}" psql "host=${PG_HOST} port=${PG_PORT:-5432} dbname=postgres user=${ADMIN_USER} ${SSL_OPTS}" \
  -c "DROP DATABASE IF EXISTS ${TEMP_DB};"
echo "Prueba de recuperación P11 completada exitosamente."
