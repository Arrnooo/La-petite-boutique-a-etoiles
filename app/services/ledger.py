"""Registre des mouvements d'étoiles. Les fonctions d'écriture doivent être appelées dans tx()."""
from .. import clock
from ..errors import ErreurMetier


def account_id(conn, child_id: int, type_: str = "courant") -> int:
    row = conn.execute(
        "SELECT id FROM accounts WHERE child_id = ? AND type = ?", (child_id, type_)
    ).fetchone()
    if not row:
        raise ErreurMetier("Compte introuvable.")
    return row["id"]


def balance(conn, child_id: int, type_: str = "courant") -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(l.montant), 0) AS s FROM ledger l "
        "JOIN accounts a ON a.id = l.account_id WHERE a.child_id = ? AND a.type = ?",
        (child_id, type_),
    ).fetchone()
    return row["s"]


def balances(conn, type_: str = "courant") -> dict[int, int]:
    rows = conn.execute(
        "SELECT a.child_id, COALESCE(SUM(l.montant), 0) AS s FROM accounts a "
        "LEFT JOIN ledger l ON l.account_id = a.id WHERE a.type = ? GROUP BY a.child_id",
        (type_,),
    ).fetchall()
    return {r["child_id"]: r["s"] for r in rows}


def add_entry(conn, child_id: int, montant: int, type_: str, commentaire: str = "",
              parent_id: int | None = None, ligne_id: int | None = None,
              compte: str = "courant", autoriser_negatif: bool = False) -> int | None:
    """Ajoute un mouvement. Refuse un solde négatif (sauf demande explicite)."""
    if montant == 0:
        return None
    if montant < 0 and not autoriser_negatif and balance(conn, child_id, compte) + montant < 0:
        raise ErreurMetier("Solde insuffisant.")
    cur = conn.execute(
        "INSERT INTO ledger(account_id, montant, type, commentaire, parent_id, ligne_id, cree_le) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (account_id(conn, child_id, compte), montant, type_, commentaire.strip(),
         parent_id, ligne_id, clock.stamp()),
    )
    return cur.lastrowid


def history(conn, child_id: int, compte: str = "courant"):
    """Relevé de compte : plus récent en premier, avec le solde après chaque mouvement."""
    rows = conn.execute(
        "SELECT l.*, p.nom AS parent_nom FROM ledger l "
        "JOIN accounts a ON a.id = l.account_id LEFT JOIN parents p ON p.id = l.parent_id "
        "WHERE a.child_id = ? AND a.type = ? ORDER BY l.id",
        (child_id, compte),
    ).fetchall()
    out, solde = [], 0
    for r in rows:
        solde += r["montant"]
        out.append({**dict(r), "solde_apres": solde})
    out.reverse()
    return out


def ajuster(conn, child_id: int, montant: int, commentaire: str, parent_id: int) -> None:
    if montant == 0:
        raise ErreurMetier("Le montant ne peut pas être nul.")
    if not commentaire.strip():
        raise ErreurMetier("Un commentaire est obligatoire pour un ajustement manuel.")
    from ..db import tx
    with tx(conn):
        add_entry(conn, child_id, montant, "ajustement", commentaire, parent_id)
