#!/usr/bin/env bash
# Installation / mise à jour de la Banque à étoiles DANS un Debian/Ubuntu (conteneur LXC ou autre).
# Idempotent : peut être relancé à chaque mise à jour. Les données (/var/lib/etoiles) ne sont jamais touchées.
# À exécuter en root depuis le dossier du projet (ex. /opt/etoiles) : bash install/setup.sh
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/etoiles}"
DATA_DIR="${DATA_DIR:-/var/lib/etoiles}"
PORT="${PORT:-8000}"
TZ_APP="${TZ_APP:-Europe/Paris}"
SERVICE_USER="etoiles"

[ "$(id -u)" -eq 0 ] || { echo "À lancer en root." >&2; exit 1; }
[ -f "$APP_DIR/requirements.txt" ] || { echo "Projet introuvable dans $APP_DIR." >&2; exit 1; }

export DEBIAN_FRONTEND=noninteractive
echo "==> Paquets système"
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip ca-certificates tzdata >/dev/null

echo "==> Utilisateur et dossiers"
id "$SERVICE_USER" >/dev/null 2>&1 || useradd --system --home-dir "$DATA_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"
mkdir -p "$DATA_DIR"
chown -R "$SERVICE_USER":"$SERVICE_USER" "$DATA_DIR"
chmod 750 "$DATA_DIR"
ln -sf "/usr/share/zoneinfo/$TZ_APP" /etc/localtime 2>/dev/null || true

echo "==> Environnement Python"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install --quiet --upgrade pip
"$APP_DIR/venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
chown -R root:root "$APP_DIR"
chmod -R a+rX "$APP_DIR"

echo "==> Service systemd"
cat > /etc/systemd/system/etoiles.service <<UNIT
[Unit]
Description=Banque à étoiles
After=network.target

[Service]
User=$SERVICE_USER
WorkingDirectory=$APP_DIR
Environment=ETOILES_DB=$DATA_DIR/etoiles.db
Environment=ETOILES_BACKUP_DIR=$DATA_DIR/backups
Environment=ETOILES_TZ=$TZ_APP
ExecStart=$APP_DIR/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port $PORT
Restart=always
RestartSec=3
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable etoiles.service >/dev/null 2>&1
systemctl restart etoiles.service

sleep 2
if systemctl is-active --quiet etoiles.service; then
  IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
  echo "==> OK : http://${IP:-<ip-du-conteneur>}:$PORT"
else
  echo "Le service ne démarre pas. Voir : journalctl -u etoiles -n 50" >&2
  exit 1
fi
