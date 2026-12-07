"""Code parent (6 chiffres) protégeant l'onglet Paramètres."""
import re
from datetime import timedelta

from .. import clock
from ..db import tx
from ..errors import ErreurMetier
from ..security import hash_secret, verify_secret
from . import settings

CODE_RE = re.compile(r"^\d{6}$")


def code_defini(conn) -> bool:
    return settings.get(conn, "code_parent_hash") is not None


def definir_code(conn, code: str) -> None:
    if not CODE_RE.match(code or ""):
        raise ErreurMetier("Le code parent doit contenir exactement 6 chiffres.")
    with tx(conn):
        settings.set_(conn, "code_parent_hash", hash_secret(code))
        settings.set_(conn, "code_essais", 0)
        settings.set_(conn, "code_bloque_jusqu_a", "")


def changer_code(conn, ancien: str, nouveau: str) -> None:
    verifier_code(conn, ancien)
    definir_code(conn, nouveau)


def verifier_code(conn, code: str) -> None:
    erreur = None
    with tx(conn):
        stocke = settings.get(conn, "code_parent_hash")
        if stocke is None:
            raise ErreurMetier("Aucun code parent défini.")
        now = clock.now()
        bloque = settings.get(conn, "code_bloque_jusqu_a", "")
        if bloque and clock.parse(bloque) > now:
            reste = int((clock.parse(bloque) - now).total_seconds() // 60) + 1
            raise ErreurMetier(f"Trop d'essais. Réessayez dans {reste} min.")
        if verify_secret(code or "", stocke):
            settings.set_(conn, "code_essais", 0)
            settings.set_(conn, "code_bloque_jusqu_a", "")
        else:
            essais = settings.get_int(conn, "code_essais", 0) + 1
            if essais >= settings.get_int(conn, "verrou_essais", 3):
                settings.set_(conn, "code_essais", 0)
                settings.set_(conn, "code_bloque_jusqu_a",
                              clock.stamp(now + timedelta(minutes=settings.get_int(conn, "verrou_minutes", 5))))
                erreur = "Code incorrect. Trop d'essais : accès bloqué quelques minutes."
            else:
                settings.set_(conn, "code_essais", essais)
                erreur = "Code incorrect."
    if erreur:
        raise ErreurMetier(erreur)
