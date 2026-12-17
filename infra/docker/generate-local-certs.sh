#!/usr/bin/env bash
set -euo pipefail

CERT_DIR="$(cd "$(dirname "$0")" && pwd)/certs"
mkdir -p "$CERT_DIR"

if [ -f "$CERT_DIR/ca.crt" ] && [ -f "$CERT_DIR/pg-server.crt" ] && [ -f "$CERT_DIR/nginx.crt" ]; then
  echo "Certificados locales ya existen en $CERT_DIR"
  exit 0
fi

# 1. Autoridad Certificadora local (simula RDS Root CA, compatible con Python 3.14+ / OpenSSL 3)
openssl genrsa -out "$CERT_DIR/ca.key" 2048
openssl req -x509 -new -nodes -key "$CERT_DIR/ca.key" -sha256 -days 365 \
  -out "$CERT_DIR/ca.crt" -subj "/CN=MediStock-Local-CA" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"

# 2. Certificado PostgreSQL con SAN (DNS:postgres, DNS:localhost) para verify-full
cat > "$CERT_DIR/pg.ext" <<EOF
authorityKeyIdentifier=keyid,issuer
basicConstraints=CA:FALSE
keyUsage = digitalSignature, keyEncipherment
subjectAltName = DNS:postgres,DNS:localhost,IP:127.0.0.1
EOF

openssl genrsa -out "$CERT_DIR/pg-server.key" 2048
openssl req -new -key "$CERT_DIR/pg-server.key" -out "$CERT_DIR/pg-server.csr" -subj "/CN=postgres"
openssl x509 -req -in "$CERT_DIR/pg-server.csr" -CA "$CERT_DIR/ca.crt" -CAkey "$CERT_DIR/ca.key" \
  -CAcreateserial -out "$CERT_DIR/pg-server.crt" -days 365 -sha256 -extfile "$CERT_DIR/pg.ext"

# 3. Certificado Nginx HTTPS local
cat > "$CERT_DIR/nginx.ext" <<EOF
authorityKeyIdentifier=keyid,issuer
basicConstraints=CA:FALSE
keyUsage = digitalSignature, keyEncipherment
subjectAltName = DNS:localhost,IP:127.0.0.1
EOF

openssl genrsa -out "$CERT_DIR/nginx.key" 2048
openssl req -new -key "$CERT_DIR/nginx.key" -out "$CERT_DIR/nginx.csr" -subj "/CN=localhost"
openssl x509 -req -in "$CERT_DIR/nginx.csr" -CA "$CERT_DIR/ca.crt" -CAkey "$CERT_DIR/ca.key" \
  -CAcreateserial -out "$CERT_DIR/nginx.crt" -days 365 -sha256 -extfile "$CERT_DIR/nginx.ext"

chmod 644 "$CERT_DIR"/*.crt
chmod 600 "$CERT_DIR/ca.key" "$CERT_DIR/nginx.key"
# Postgres alpine corre con UID 70 (o 999 en debian); el contenedor copia y ajusta permisos en init
chmod 644 "$CERT_DIR/pg-server.key"
echo "Certificados TLS locales generados en $CERT_DIR"
