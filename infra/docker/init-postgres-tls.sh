#!/usr/bin/env bash
set -euo pipefail

# Copiar certificados con permisos estrictos exigidos por PostgreSQL
mkdir -p /var/lib/postgresql/ssl
cp /certs/ca.crt /var/lib/postgresql/ssl/ca.crt
cp /certs/pg-server.crt /var/lib/postgresql/ssl/server.crt
cp /certs/pg-server.key /var/lib/postgresql/ssl/server.key
chown postgres:postgres /var/lib/postgresql/ssl/*
chmod 600 /var/lib/postgresql/ssl/server.key
chmod 644 /var/lib/postgresql/ssl/server.crt /var/lib/postgresql/ssl/ca.crt

# Configurar TLS obligatorio en PostgreSQL
cat >> "$PGDATA/postgresql.conf" <<EOF
ssl = on
ssl_cert_file = '/var/lib/postgresql/ssl/server.crt'
ssl_key_file = '/var/lib/postgresql/ssl/server.key'
ssl_ca_file = '/var/lib/postgresql/ssl/ca.crt'
ssl_min_protocol_version = 'TLSv1.2'
EOF

# Rechazar cualquier conexión sin TLS (hostnossl -> reject)
cat > "$PGDATA/pg_hba.conf" <<EOF
local   all             all                                     trust
hostssl all             all             127.0.0.1/32            scram-sha-256
hostssl all             all             ::1/128                 scram-sha-256
hostssl all             all             0.0.0.0/0               scram-sha-256
hostnossl all           all             0.0.0.0/0               reject
EOF

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
  CREATE ROLE medistock_migrator WITH LOGIN PASSWORD '${PG_MIGRATOR_PASSWORD}';
  CREATE ROLE medistock_app WITH LOGIN PASSWORD '${PG_APP_PASSWORD}';
  CREATE ROLE medistock_dac_tester WITH LOGIN PASSWORD '${PG_DAC_TESTER_PASSWORD}';
  CREATE DATABASE medistock_db OWNER medistock_migrator;
EOSQL

# Ejecutar DDL con la cuenta de migraciones (dueña del esquema)
PGPASSWORD="${PG_MIGRATOR_PASSWORD}" psql -v ON_ERROR_STOP=1 \
  --username medistock_migrator --dbname medistock_db -f /sql/01_schema_migrator.sql

# Aplicar principio de mínimo privilegio y preparación DAC
PGPASSWORD="${PG_MIGRATOR_PASSWORD}" psql -v ON_ERROR_STOP=1 \
  --username medistock_migrator --dbname medistock_db -f /sql/02_roles_least_privilege.sql
