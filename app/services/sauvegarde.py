"""Sauvegarde quotidienne de la base (copie cohérente via l'API de backup SQLite)."""
import sqlite3

from .. import clock
from ..db import backup_dir

CONSERVER = 14


def sauvegarder(conn) -> bool:
    dossier = backup_dir()
    dossier.mkdir(parents=True, exist_ok=True)
    cible = dossier / f"etoiles-{clock.today().isoformat()}.db"
    if cible.exists():
        return False
    dest = sqlite3.connect(cible)
    try:
        conn.backup(dest)
    finally:
        dest.close()
    for ancien in sorted(dossier.glob("etoiles-*.db"))[:-CONSERVER]:
        ancien.unlink()
    return True
