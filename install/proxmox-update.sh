#!/usr/bin/env bash
# Met à jour l'application dans un conteneur existant. Les données ne sont jamais touchées.
# Usage (sur l'hôte Proxmox, depuis le dépôt à jour) : bash install/proxmox-update.sh <CTID>
# Si le conteneur a été installé depuis GitHub (dossier .git présent), fait un 'git pull'.
set -euo pipefail
CTID="${1:?Usage : $0 <CTID>}"
command -v pct >/dev/null 2>&1 || { echo "À lancer sur l'hôte Proxmox." >&2; exit 1; }
pct status "$CTID" | grep -q running || { echo "Le conteneur $CTID n'est pas démarré." >&2; exit 1; }

# Sauvegarde de sécurité de la base avant mise à jour
pct exec "$CTID" -- bash -c 'f=/var/lib/etoiles/etoiles.db; [ -f "$f" ] && cp "$f" "/var/lib/etoiles/avant-maj-$(date +%F-%H%M).db" || true'

if pct exec "$CTID" -- test -d /opt/etoiles/.git; then
  pct exec "$CTID" -- git -C /opt/etoiles pull --ff-only
else
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
  [ -d "$PROJECT_DIR/app" ] || { echo "Projet introuvable à côté du script." >&2; exit 1; }
  TMP="$(mktemp /tmp/etoiles-XXXXXX.tar.gz)"
  tar -czf "$TMP" -C "$PROJECT_DIR" --exclude=.git --exclude=venv --exclude=data --exclude=__pycache__ .
  pct push "$CTID" "$TMP" /tmp/etoiles.tar.gz
  rm -f "$TMP"
  pct exec "$CTID" -- tar -xzf /tmp/etoiles.tar.gz -C /opt/etoiles
  pct exec "$CTID" -- rm -f /tmp/etoiles.tar.gz
fi
pct exec "$CTID" -- bash /opt/etoiles/install/setup.sh
