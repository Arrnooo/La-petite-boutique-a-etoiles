"""Empreinte de l'état visible par les parents.

Les pages interrogent /api/etat toutes les 5 s ; quand l'empreinte change (autre téléphone,
autre parent, modification du catalogue…), la page se recharge. Aucune donnée sensible n'y figure.
"""
import hashlib

REQUETES = (
    "SELECT COALESCE(MAX(id), 0), COUNT(*) FROM ledger",
    "SELECT id, statut, maj_le FROM purchase_lines ORDER BY id",
    "SELECT id, nom, emoji, prix, actif, ordre FROM catalog_items ORDER BY id",
    "SELECT id, nom, emoji, etoiles, frequence, actif, ordre FROM bonus_items ORDER BY id",
    "SELECT id, nom, actif FROM children ORDER BY id",
    "SELECT id, nom FROM parents ORDER BY id",
    "SELECT child_id, bonus_id, date FROM checklist_log ORDER BY child_id, bonus_id, date",
    "SELECT cle, valeur FROM settings WHERE cle IN ('paye_hebdo', 'penalite_pct') ORDER BY cle",
)


def empreinte(conn) -> str:
    h = hashlib.sha256()
    for q in REQUETES:
        for ligne in conn.execute(q).fetchall():
            h.update(repr(tuple(ligne)).encode())
        h.update(b"|")
    return h.hexdigest()[:16]
