from datetime import date, timedelta

from .. import clock
from ..db import tx
from ..errors import ErreurMetier
from . import ledger

JOURS_RATTRAPAGE = 7


def applicable(frequence: str, d: date) -> bool:
    return frequence == "jour" or d.weekday() >= 5  # weekend = samedi/dimanche


def date_valide(d: date) -> None:
    t = clock.today()
    if d > t:
        raise ErreurMetier("Impossible de cocher une date future.")
    if d < t - timedelta(days=JOURS_RATTRAPAGE):
        raise ErreurMetier(f"Impossible de modifier plus de {JOURS_RATTRAPAGE} jours en arrière.")


def etat(conn, child_id: int, d: date):
    faits = {r["bonus_id"] for r in conn.execute(
        "SELECT bonus_id FROM checklist_log WHERE child_id = ? AND date = ?", (child_id, d.isoformat()))}
    items = conn.execute("SELECT * FROM bonus_items WHERE actif = 1 ORDER BY frequence, ordre, id").fetchall()
    return [{**dict(i), "fait": i["id"] in faits} for i in items if applicable(i["frequence"], d)]


def cocher(conn, child_id: int, bonus_id: int, d: date, parent_id: int) -> None:
    date_valide(d)
    with tx(conn):
        item = conn.execute("SELECT * FROM bonus_items WHERE id = ? AND actif = 1", (bonus_id,)).fetchone()
        if not item or not applicable(item["frequence"], d):
            raise ErreurMetier("Ce bonus n'est pas disponible ce jour-là.")
        cur = conn.execute("INSERT OR IGNORE INTO checklist_log(child_id, bonus_id, date, etoiles) VALUES (?, ?, ?, ?)",
                           (child_id, bonus_id, d.isoformat(), item["etoiles"]))
        if not cur.rowcount:
            raise ErreurMetier("Déjà coché pour ce jour.")
        ledger.add_entry(conn, child_id, item["etoiles"], "bonus",
                         f"{item['nom']} ({d.strftime('%d/%m')})", parent_id)


def decocher(conn, child_id: int, bonus_id: int, d: date, parent_id: int) -> None:
    """Corrige une erreur de saisie : écriture inverse commentée, jamais de suppression du registre."""
    date_valide(d)
    with tx(conn):
        log = conn.execute("SELECT * FROM checklist_log WHERE child_id = ? AND bonus_id = ? AND date = ?",
                           (child_id, bonus_id, d.isoformat())).fetchone()
        if not log:
            raise ErreurMetier("Ce bonus n'était pas coché.")
        item = conn.execute("SELECT nom FROM bonus_items WHERE id = ?", (bonus_id,)).fetchone()
        ledger.add_entry(conn, child_id, -log["etoiles"], "correction",
                         f"Correction : {item['nom']} ({d.strftime('%d/%m')})", parent_id)
        conn.execute("DELETE FROM checklist_log WHERE child_id = ? AND bonus_id = ? AND date = ?",
                     (child_id, bonus_id, d.isoformat()))
