#!/usr/bin/env bash
# ==============================================================================
# postgres-ec2-fallback.sh — Alternativa si RDS no está disponible en Free Plan
# Instala PostgreSQL en una instancia EC2 privada con volumen EBS cifrado,
# TLS obligatorio (ssl=on) y reglas pg_hba hostssl restringidas a la VPC.
# ==============================================================================
set -euo pipefail

APP_SUBNET_CIDR="${1:-172.31.0.0/16}"
PG_CERT_DIR="/etc/postgresql/ssl"

if command -v dnf >/dev/null 2>&1; then
  sudo dnf install -y postgresql15-server openssl
  sudo postgresql-setup --initdb
  PG_DATA="/var/lib/pgsql/data"
  PG_SVC="postgresql"
elif command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y postgresql openssl
  PG_VER=$(ls /etc/postgresql | head -n1)
  PG_DATA="/etc/postgresql/${PG_VER}/main"
  PG_SVC="postgresql"
fi

sudo mkdir -p "$PG_CERT_DIR"
sudo openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout "$PG_CERT_DIR/server.key" \
  -out "$PG_CERT_DIR/server.crt" \
  -subj "/CN=medistock-pg-private"
sudo cp "$PG_CERT_DIR/server.crt" "$PG_CERT_DIR/ca.crt"
sudo chown -R postgres:postgres "$PG_CERT_DIR"
sudo chmod 600 "$PG_CERT_DIR/server.key"

sudo tee -a "$PG_DATA/postgresql.conf" >/dev/null <<EOF
listen_addresses = '*'
ssl = on
ssl_cert_file = '$PG_CERT_DIR/server.crt'
ssl_key_file = '$PG_CERT_DIR/server.key'
ssl_ca_file = '$PG_CERT_DIR/ca.crt'
ssl_min_protocol_version = 'TLSv1.2'
password_encryption = scram-sha-256
EOF

sudo tee "$PG_DATA/pg_hba.conf" >/dev/null <<EOF
local   all             postgres                                peer
hostssl all             all             127.0.0.1/32            scram-sha-256
hostssl all             all             $APP_SUBNET_CIDR        scram-sha-256
hostnossl all           all             0.0.0.0/0               reject
EOF

sudo systemctl enable --now "$PG_SVC"
echo "PostgreSQL privado con TLS obligatorio configurado en $PG_DATA."
