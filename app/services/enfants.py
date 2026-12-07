import re
from datetime import timedelta

from .. import clock
from ..db import tx
from ..errors import ErreurMetier
from ..security import hash_secret, verify_secret
from . import settings
from .paye import semaine_cle

PIN_RE = re.compile(r"^\d{4}$")


def liste(conn, actifs_seulement: bool = True):
    q = "SELECT * FROM children" + (" WHERE actif = 1" if actifs_seulement else "") + " ORDER BY id"
    return conn.execute(q).fetchall()


def get(conn, child_id: int):
    row = conn.execute("SELECT * FROM children WHERE id = ?", (child_id,)).fetchone()
    if not row:
        raise ErreurMetier("Enfant introuvable.")
    return row


def _nom(nom: str) -> str:
    nom = (nom or "").strip()
    if not nom or len(nom) > 40:
        raise ErreurMetier("Le prénom doit faire entre 1 et 40 caractères.")
    return nom


def _pin(pin: str) -> str:
    if not PIN_RE.match(pin or ""):
        raise ErreurMetier("Le PIN doit contenir exactement 4 chiffres.")
    return pin


def creer(conn, nom: str, pin: str) -> int:
    nom, pin = _nom(nom), _pin(pin)
    with tx(conn):
        cur = conn.execute(
            "INSERT INTO children(nom, pin_hash, cree_le) VALUES (?, ?, ?)",
            (nom, hash_secret(pin), clock.stamp()),
        )
        cid = cur.lastrowid
        conn.executemany("INSERT INTO accounts(child_id, type) VALUES (?, ?)",
                         [(cid, "courant"), (cid, "epargne")])
        # Pas de paye rétroactive pour la semaine de création.
        conn.execute("INSERT INTO paye_log(child_id, semaine) VALUES (?, ?)",
                     (cid, semaine_cle(clock.today())))
    return cid


def modifier(conn, child_id: int, nom: str, actif: bool) -> None:
    nom = _nom(nom)
    with tx(conn):
        conn.execute("UPDATE children SET nom = ?, actif = ? WHERE id = ?",
                     (nom, 1 if actif else 0, child_id))


def changer_pin(conn, child_id: int, pin: str) -> None:
    pin = _pin(pin)
    with tx(conn):
        conn.execute(
            "UPDATE children SET pin_hash = ?, essais_rates = 0, bloque_jusqu_a = NULL WHERE id = ?",
            (hash_secret(pin), child_id),
        )


def debloquer(conn, child_id: int) -> None:
    with tx(conn):
        conn.execute("UPDATE children SET essais_rates = 0, bloque_jusqu_a = NULL WHERE id = ?",
                     (child_id,))


def verifier_pin(conn, child_id: int, pin: str) -> None:
    """Vérifie le PIN. Compte les échecs et verrouille après N essais (écriture persistée même en cas d'échec)."""
    erreur = None
    with tx(conn):
        child = get(conn, child_id)
        if not child["actif"]:
            raise ErreurMetier("Ce compte est désactivé.")
        now = clock.now()
        if child["bloque_jusqu_a"] and clock.parse(child["bloque_jusqu_a"]) > now:
            reste = int((clock.parse(child["bloque_jusqu_a"]) - now).total_seconds() // 60) + 1
            raise ErreurMetier(f"PIN bloqué. Réessaie dans {reste} min (ou un parent peut débloquer).")
        if verify_secret(pin or "", child["pin_hash"]):
            conn.execute("UPDATE children SET essais_rates = 0, bloque_jusqu_a = NULL WHERE id = ?",
                         (child_id,))
        else:
            essais = child["essais_rates"] + 1
            max_essais = settings.get_int(conn, "verrou_essais", 3)
            if essais >= max_essais:
                fin = clock.stamp(now + timedelta(minutes=settings.get_int(conn, "verrou_minutes", 5)))
                conn.execute("UPDATE children SET essais_rates = 0, bloque_jusqu_a = ? WHERE id = ?",
                             (fin, child_id))
                erreur = "PIN incorrect. Trop d'essais : compte bloqué quelques minutes."
            else:
                conn.execute("UPDATE children SET essais_rates = ? WHERE id = ?", (essais, child_id))
                erreur = f"PIN incorrect ({max_essais - essais} essai(s) restant(s))."
    if erreur:
        raise ErreurMetier(erreur)
