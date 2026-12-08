#!/usr/bin/env bash
# Crée un conteneur LXC Debian sur Proxmox VE et y installe la Banque à étoiles.
# À lancer en root sur l'HÔTE Proxmox (pas dans un conteneur).
#
# Deux modes :
#   1) depuis une copie du projet :   bash install/proxmox-install.sh
#   2) depuis GitHub (le projet est cloné dans le conteneur) :
#        REPO_URL=https://github.com/Arrnooo/La-petite-boutique-a-etoiles.git bash proxmox-install.sh
#
# Réglages (variables d'environnement, toutes facultatives) :
#   CTID=120  CT_NAME=etoiles  STORAGE=local-lvm  TEMPLATE_STORAGE=local  BRIDGE=vmbr0
#   DISK_GB=4  RAM_MB=512  CORES=1  IP=dhcp (ou 192.168.1.50/24)  GATEWAY=192.168.1.1  PORT=8000
#   TZ_APP=Europe/Paris
set -euo pipefail

CT_NAME="${CT_NAME:-etoiles}"
STORAGE="${STORAGE:-local-lvm}"
TEMPLATE_STORAGE="${TEMPLATE_STORAGE:-local}"
BRIDGE="${BRIDGE:-vmbr0}"
DISK_GB="${DISK_GB:-4}"
RAM_MB="${RAM_MB:-512}"
CORES="${CORES:-1}"
IP="${IP:-dhcp}"
GATEWAY="${GATEWAY:-}"
PORT="${PORT:-8000}"
TZ_APP="${TZ_APP:-Europe/Paris}"
REPO_URL="${REPO_URL:-}"
BRANCH="${BRANCH:-main}"

die() { echo "ERREUR : $*" >&2; exit 1; }

command -v pct >/dev/null 2>&1 || die "pct introuvable : ce script se lance sur l'hôte Proxmox VE."
[ "$(id -u)" -eq 0 ] || die "À lancer en root."

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
if [ -z "$REPO_URL" ]; then
  [ -f "$PROJECT_DIR/requirements.txt" ] && [ -d "$PROJECT_DIR/app" ] \
    || die "Projet introuvable à côté du script. Lancez-le depuis le dépôt, ou définissez REPO_URL."
  MODE=local
else
  MODE=git
fi

CTID="${CTID:-$(pvesh get /cluster/nextid)}"
pct status "$CTID" >/dev/null 2>&1 && die "Le conteneur $CTID existe déjà (choisissez un autre CTID)."
pvesm status | awk 'NR>1 {print $1}' | grep -qx "$STORAGE" \
  || die "Stockage '$STORAGE' introuvable (voir 'pvesm status'). Relancez avec STORAGE=<nom>."

echo "==> Modèle Debian 12"
pveam update >/dev/null
ARCH="$(dpkg --print-architecture)"
# Modèle Debian 12 correspondant à l'architecture de l'hôte (un modèle d'une autre architecture fait échouer la création).
TEMPLATE="$(pveam available --section system | awk '$2 ~ /^debian-12-standard/ {print $2}' | grep "_${ARCH}[.]" | sort -V | tail -1)"
[ -n "$TEMPLATE" ] || die "Aucun modèle debian-12-standard trouvé pour l'architecture $ARCH."
pveam list "$TEMPLATE_STORAGE" | grep -q "$TEMPLATE" || pveam download "$TEMPLATE_STORAGE" "$TEMPLATE"

NET="name=eth0,bridge=$BRIDGE,ip=$IP"
[ "$IP" != "dhcp" ] && [ -n "$GATEWAY" ] && NET="$NET,gw=$GATEWAY"

echo "==> Création du conteneur $CTID ($CT_NAME)"
pct create "$CTID" "$TEMPLATE_STORAGE:vztmpl/$TEMPLATE" \
  --hostname "$CT_NAME" --cores "$CORES" --memory "$RAM_MB" --swap 256 \
  --rootfs "$STORAGE:$DISK_GB" --net0 "$NET" \
  --unprivileged 1 --onboot 1 --ostype debian --timezone host

pct start "$CTID"

echo "==> Attente du réseau dans le conteneur"
for _ in $(seq 1 30); do
  pct exec "$CTID" -- getent hosts deb.debian.org >/dev/null 2>&1 && break
  sleep 2
done
pct exec "$CTID" -- getent hosts deb.debian.org >/dev/null 2>&1 \
  || die "Pas de réseau dans le conteneur (DHCP/bridge/passerelle ?). Le conteneur $CTID reste créé pour diagnostic."

echo "==> Dépôt du projet ($MODE)"
pct exec "$CTID" -- mkdir -p /opt/etoiles
if [ "$MODE" = local ]; then
  TMP="$(mktemp /tmp/etoiles-XXXXXX.tar.gz)"
  tar -czf "$TMP" -C "$PROJECT_DIR" --exclude=.git --exclude=venv --exclude=data --exclude=__pycache__ .
  pct push "$CTID" "$TMP" /tmp/etoiles.tar.gz
  rm -f "$TMP"
  pct exec "$CTID" -- tar -xzf /tmp/etoiles.tar.gz -C /opt/etoiles
  pct exec "$CTID" -- rm -f /tmp/etoiles.tar.gz
else
  pct exec "$CTID" -- bash -c "apt-get update -qq && apt-get install -y -qq git ca-certificates >/dev/null"
  pct exec "$CTID" -- git clone --depth 1 --branch "$BRANCH" "$REPO_URL" /opt/etoiles
fi

echo "==> Installation de l'application"
pct exec "$CTID" -- env PORT="$PORT" TZ_APP="$TZ_APP" bash /opt/etoiles/install/setup.sh

CT_IP="$(pct exec "$CTID" -- hostname -I 2>/dev/null | awk '{print $1}')"
cat <<MSG

============================================================
 Banque à étoiles installée dans le conteneur $CTID
 Adresse : http://${CT_IP:-<ip>}:$PORT   (via WireGuard hors de chez vous)
 Conseil : réservez cette IP dans votre routeur (bail DHCP fixe).
 Données : /var/lib/etoiles dans le conteneur (sauvegardé avec le conteneur par vzdump).
 Mise à jour : bash install/proxmox-update.sh $CTID
============================================================
MSG
