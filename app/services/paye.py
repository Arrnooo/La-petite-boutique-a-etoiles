"""Paye hebdomadaire automatique, une seule fois par enfant et par semaine ISO."""
from datetime import date

from .. import clock
from ..db import tx
from . import ledger, settings


def semaine_cle(d: date) -> str:
    iso = d.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def verser_paye(conn, jour: date | None = None) -> int:
    """Verse la paye de la semaine en cours aux enfants actifs qui ne l'ont pas reçue. Renvoie le nombre de versements."""
    montant = settings.get_int(conn, "paye_hebdo", 0)
    if montant <= 0:
        return 0
    semaine = semaine_cle(jour or clock.today())
    n = 0
    with tx(conn):
        for c in conn.execute("SELECT id FROM children WHERE actif = 1").fetchall():
            cur = conn.execute("INSERT OR IGNORE INTO paye_log(child_id, semaine) VALUES (?, ?)",
                               (c["id"], semaine))
            if cur.rowcount:
                ledger.add_entry(conn, c["id"], montant, "paye", f"Paye hebdomadaire {semaine}")
                n += 1
    return n
