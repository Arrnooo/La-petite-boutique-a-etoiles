from ..db import tx
from ..errors import ErreurMetier


def _check(nom: str, valeur: int, label: str) -> str:
    nom = (nom or "").strip()
    if not nom or len(nom) > 120:
        raise ErreurMetier("Le nom doit faire entre 1 et 120 caractères.")
    if valeur < (0 if label == "prix" else 1) or valeur > 10000:
        raise ErreurMetier(f"Valeur de {label} invalide.")
    return nom


def privileges(conn, actifs_seulement=True):
    q = "SELECT * FROM catalog_items" + (" WHERE actif = 1" if actifs_seulement else "") + " ORDER BY ordre, id"
    return conn.execute(q).fetchall()


def bonus(conn, actifs_seulement=True):
    q = "SELECT * FROM bonus_items" + (" WHERE actif = 1" if actifs_seulement else "") + " ORDER BY frequence, ordre, id"
    return conn.execute(q).fetchall()


def ajouter_privilege(conn, nom, emoji, prix, ordre=0):
    nom = _check(nom, prix, "prix")
    with tx(conn):
        conn.execute("INSERT INTO catalog_items(nom, emoji, prix, ordre) VALUES (?, ?, ?, ?)",
                     (nom, (emoji or "").strip(), prix, ordre))


def modifier_privilege(conn, item_id, nom, emoji, prix, actif, ordre):
    nom = _check(nom, prix, "prix")
    with tx(conn):
        conn.execute("UPDATE catalog_items SET nom=?, emoji=?, prix=?, actif=?, ordre=? WHERE id=?",
                     (nom, (emoji or "").strip(), prix, 1 if actif else 0, ordre, item_id))


def ajouter_bonus(conn, nom, emoji, etoiles, frequence, ordre=0):
    nom = _check(nom, etoiles, "étoiles")
    if frequence not in ("jour", "weekend"):
        raise ErreurMetier("Fréquence invalide.")
    with tx(conn):
        conn.execute("INSERT INTO bonus_items(nom, emoji, etoiles, frequence, ordre) VALUES (?, ?, ?, ?, ?)",
                     (nom, (emoji or "").strip(), etoiles, frequence, ordre))


def modifier_bonus(conn, bonus_id, nom, emoji, etoiles, frequence, actif, ordre):
    nom = _check(nom, etoiles, "étoiles")
    if frequence not in ("jour", "weekend"):
        raise ErreurMetier("Fréquence invalide.")
    with tx(conn):
        conn.execute("UPDATE bonus_items SET nom=?, emoji=?, etoiles=?, frequence=?, actif=?, ordre=? WHERE id=?",
                     (nom, (emoji or "").strip(), etoiles, frequence, 1 if actif else 0, ordre, bonus_id))
