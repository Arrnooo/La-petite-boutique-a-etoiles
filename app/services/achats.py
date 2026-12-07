import math

from .. import clock
from ..db import tx
from ..errors import ErreurMetier
from . import enfants, ledger, settings

MAX_PAR_ARTICLE = 10
STATUTS_EN_ATTENTE = ("a_honorer", "reporte")


def payer(conn, child_id: int, pin: str, panier: dict[int, int], parent_id: int) -> int:
    """Valide le PIN puis débite le panier. Renvoie l'id de l'achat."""
    panier = {i: q for i, q in panier.items() if q > 0}
    if not panier:
        raise ErreurMetier("Le panier est vide.")
    if any(q > MAX_PAR_ARTICLE for q in panier.values()):
        raise ErreurMetier(f"Maximum {MAX_PAR_ARTICLE} exemplaires par article.")
    enfants.verifier_pin(conn, child_id, pin)
    with tx(conn):
        items = {}
        for item_id in panier:
            row = conn.execute("SELECT * FROM catalog_items WHERE id = ? AND actif = 1", (item_id,)).fetchone()
            if not row:
                raise ErreurMetier("Un article n'est plus disponible : recharge la boutique.")
            items[item_id] = row
        total = sum(items[i]["prix"] * q for i, q in panier.items())
        if ledger.balance(conn, child_id) < total:
            raise ErreurMetier("Solde insuffisant pour ce panier.")
        now = clock.stamp()
        purchase_id = conn.execute(
            "INSERT INTO purchases(child_id, total, cree_le) VALUES (?, ?, ?)", (child_id, total, now)
        ).lastrowid
        for item_id, q in panier.items():
            it = items[item_id]
            for _ in range(q):
                conn.execute(
                    "INSERT INTO purchase_lines(purchase_id, item_id, nom, emoji, prix_fige, parent_id, maj_le) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (purchase_id, item_id, it["nom"], it["emoji"], it["prix"], parent_id, now),
                )
        detail = ", ".join(f"{q}× {items[i]['nom']}" if q > 1 else items[i]["nom"] for i, q in panier.items())
        ledger.add_entry(conn, child_id, -total, "achat", detail, parent_id)
    return purchase_id


def lignes_en_attente(conn, child_id: int | None = None):
    q = ("SELECT pl.*, p.child_id, c.nom AS enfant_nom, p.cree_le AS achete_le "
         "FROM purchase_lines pl JOIN purchases p ON p.id = pl.purchase_id "
         "JOIN children c ON c.id = p.child_id WHERE pl.statut IN ('a_honorer', 'reporte')")
    args = ()
    if child_id is not None:
        q += " AND p.child_id = ?"
        args = (child_id,)
    return conn.execute(q + " ORDER BY pl.id", args).fetchall()


def _ligne(conn, ligne_id: int):
    row = conn.execute(
        "SELECT pl.*, p.child_id FROM purchase_lines pl JOIN purchases p ON p.id = pl.purchase_id "
        "WHERE pl.id = ?", (ligne_id,)).fetchone()
    if not row:
        raise ErreurMetier("Achat introuvable.")
    if row["statut"] not in STATUTS_EN_ATTENTE:
        raise ErreurMetier("Cet achat est déjà clôturé.")
    return row


def _maj(conn, ligne_id: int, statut: str, parent_id: int, penalite: int = 0) -> None:
    conn.execute("UPDATE purchase_lines SET statut = ?, penalite = ?, parent_id = ?, maj_le = ? WHERE id = ?",
                 (statut, penalite, parent_id, clock.stamp(), ligne_id))


def honorer(conn, ligne_id: int, parent_id: int) -> None:
    with tx(conn):
        _ligne(conn, ligne_id)
        _maj(conn, ligne_id, "honore", parent_id)


def reporter(conn, ligne_id: int, parent_id: int) -> None:
    """Report (météo…) : l'achat reste en attente, sans mouvement d'étoiles."""
    with tx(conn):
        _ligne(conn, ligne_id)
        _maj(conn, ligne_id, "reporte", parent_id)


def annuler(conn, ligne_id: int, parent_id: int, avec_penalite: bool) -> int:
    """Annule : rembourse le prix payé, plus une compensation optionnelle à l'enfant. Renvoie la compensation."""
    with tx(conn):
        ligne = _ligne(conn, ligne_id)
        cid = ligne["child_id"]
        ledger.add_entry(conn, cid, ligne["prix_fige"], "remboursement",
                         f"Annulation : {ligne['nom']}", parent_id, ligne_id)
        comp = 0
        if avec_penalite:
            pct = settings.get_int(conn, "penalite_pct", 20)
            comp = math.ceil(ligne["prix_fige"] * pct / 100)
            ledger.add_entry(conn, cid, comp, "penalite",
                             f"Compensation d'annulation ({pct} %) : {ligne['nom']}", parent_id, ligne_id)
        _maj(conn, ligne_id, "annule", parent_id, comp)
    return comp
