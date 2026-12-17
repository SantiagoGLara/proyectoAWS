#!/usr/bin/env bash
# ==============================================================================
# setup-ec2.sh — Provisionamiento IaaS en Amazon Linux 2023 o Ubuntu 24.04
# Configura: usuario sin privilegios (medistock), Python venv, systemd,
# registros en /var/log/medistock, certificado RDS CA y Nginx con HTTPS.
# ==============================================================================
set -euo pipefail

APP_DIR="/opt/medistock"
LOG_DIR="/var/log/medistock"
CONF_DIR="/etc/medistock"
SSL_DIR="/etc/ssl/medistock"

if ! id -u medistock >/dev/null 2>&1; then
  sudo useradd --system --shell /sbin/nologin --home-dir "$APP_DIR" medistock
fi

sudo mkdir -p "$APP_DIR/backend" "$LOG_DIR" "$CONF_DIR" "$SSL_DIR"

if command -v dnf >/dev/null 2>&1; then
  sudo dnf update -y
  # AL2023 mantiene /usr/bin/python3 en 3.9; la aplicación usa sintaxis 3.10+.
  sudo dnf install -y python3.11 python3.11-pip nginx openssl postgresql15
  PYTHON_BIN="python3.11"
elif command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y python3 python3-venv python3-pip nginx openssl postgresql-client
  PYTHON_BIN="python3"
else
  echo "No se reconoce un gestor de paquetes compatible (dnf o apt-get)." >&2
  exit 1
fi

# Copiar aplicación desde el repositorio clonado en ./saas/backend
sudo cp -r saas/backend/app saas/backend/requirements.txt "$APP_DIR/backend/"
sudo "$PYTHON_BIN" -m venv "$APP_DIR/venv"
sudo "$APP_DIR/venv/bin/pip" install --upgrade pip
sudo "$APP_DIR/venv/bin/pip" install --no-cache-dir -r "$APP_DIR/backend/requirements.txt"

# Descargar CA oficial de Amazon RDS para validar TLS (sslmode=verify-full)
sudo curl -fsSL "https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem" \
  -o /etc/ssl/certs/rds-ca.pem
sudo chmod 644 /etc/ssl/certs/rds-ca.pem

# Certificado TLS para Nginx (en producción con dominio usar Let's Encrypt / certbot)
if [ ! -f "$SSL_DIR/privkey.pem" ]; then
  PUBLIC_HOST=$(curl -s http://169.254.169.254/latest/meta-data/public-hostname || echo "localhost")
  sudo openssl req -x509 -nodes -days 90 -newkey rsa:2048 \
    -keyout "$SSL_DIR/privkey.pem" \
    -out "$SSL_DIR/fullchain.pem" \
    -subj "/CN=${PUBLIC_HOST}"
  sudo chmod 600 "$SSL_DIR/privkey.pem"
fi

# Configurar archivo de entorno sin secretos embebidos en el código
if [ ! -f "$CONF_DIR/medistock.env" ]; then
  sudo cp .env.example "$CONF_DIR/medistock.env"
  sudo chown root:medistock "$CONF_DIR/medistock.env"
  sudo chmod 640 "$CONF_DIR/medistock.env"
  echo "IMPORTANTE: Edita $CONF_DIR/medistock.env con las credenciales reales antes de iniciar."
fi

sudo chown -R medistock:medistock "$APP_DIR" "$LOG_DIR"
sudo chmod 750 "$LOG_DIR"

# Instalar unidad systemd y configuración Nginx
sudo cp infra/ec2/medistock-saas.service /etc/systemd/system/medistock-saas.service
if [ -d /etc/nginx/conf.d ]; then
  sudo cp infra/ec2/nginx-saas.conf /etc/nginx/conf.d/medistock-saas.conf
else
  sudo cp infra/ec2/nginx-saas.conf /etc/nginx/sites-available/medistock-saas.conf
  sudo ln -sf /etc/nginx/sites-available/medistock-saas.conf /etc/nginx/sites-enabled/medistock-saas.conf
  sudo rm -f /etc/nginx/sites-enabled/default
fi

sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl enable --now medistock-saas nginx
sudo systemctl status medistock-saas --no-pager
