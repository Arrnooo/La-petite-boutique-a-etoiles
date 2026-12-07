from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from .. import security
from ..deps import erreur_vers, get_conn, parent_actuel, redirect, render
from ..errors import ErreurMetier
from ..services import auth, catalogues, enfants, settings

router = APIRouter(prefix="/parametres")
COOKIE = "param_session"
CLES_REGLAGES = {  # clé -> (minimum, maximum)
    "paye_hebdo": (0, 1000),
    "penalite_pct": (0, 100),
    "verrou_essais": (1, 10),
    "verrou_minutes": (1, 120),
    "timeout_parametres_s": (30, 3600),
}


def _prolonger(resp, conn, key):
    ttl = settings.get_int(conn, "timeout_parametres_s", 120)
    resp.set_cookie(COOKIE, security.make_session(key, ttl), max_age=ttl, httponly=True,
                    samesite="strict", path="/parametres")
    return resp


def _ok(conn, key, msg=None, err=None, ancre=""):
    return _prolonger(redirect("/parametres" + ancre, msg=msg, err=err), conn, key)


@router.get("")
def page(request: Request, parent=Depends(parent_actuel), conn=Depends(get_conn)):
    key = settings.get(conn, "secret_cookie")
    if not auth.code_defini(conn):
        return render(request, "parametres_login.html", conn, premiere_fois=True)
    if not security.session_valid(key, request.cookies.get(COOKIE)):
        return render(request, "parametres_login.html", conn, premiere_fois=False)
    ctx = dict(
        enfants=enfants.liste(conn, actifs_seulement=False),
        privileges=catalogues.privileges(conn, False),
        bonus=catalogues.bonus(conn, False),
        parents=conn.execute("SELECT * FROM parents ORDER BY id").fetchall(),
        reglages={k: settings.get_int(conn, k) for k in CLES_REGLAGES},
    )
    return _prolonger(render(request, "parametres.html", conn, **ctx), conn, key)


@router.post("/connexion")
def connexion(code: str = Form(""), code2: str = Form(""), parent=Depends(parent_actuel), conn=Depends(get_conn)):
    try:
        if not auth.code_defini(conn):
            if code != code2:
                raise ErreurMetier("Les deux codes ne correspondent pas.")
            auth.definir_code(conn, code)
        else:
            auth.verifier_code(conn, code)
    except ErreurMetier as e:
        return erreur_vers("/parametres", e)
    return _ok(conn, settings.get(conn, "secret_cookie"))


@router.post("/quitter")
def quitter(parent=Depends(parent_actuel)):
    resp = redirect("/")
    resp.delete_cookie(COOKIE, path="/parametres")
    return resp


def _exec(request: Request, conn, fn, ancre: str = ""):
    """Exécute une action de paramétrage : session requise et renouvelée, erreurs affichées sur la page."""
    key = settings.get(conn, "secret_cookie")
    if not security.session_valid(key, request.cookies.get(COOKIE)):
        return redirect("/parametres", err="Session expirée, entrez à nouveau le code.")
    try:
        msg = fn()
    except ErreurMetier as e:
        return _ok(conn, key, err=str(e), ancre=ancre)
    return _ok(conn, key, msg=msg, ancre=ancre)


def _oui(v: str | None) -> bool:
    return v == "1"


# --- Enfants -------------------------------------------------------------
@router.post("/enfants/ajouter")
def enfant_ajouter(request: Request, nom: str = Form(""), pin: str = Form(""),
                   parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return _exec(request, conn, lambda: (enfants.creer(conn, nom, pin), f"{nom.strip()} ajouté(e).")[1], "#enfants")


@router.post("/enfants/{child_id}/modifier")
def enfant_modifier(request: Request, child_id: int, nom: str = Form(""), actif: str | None = Form(None),
                    parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return _exec(request, conn, lambda: (enfants.modifier(conn, child_id, nom, _oui(actif)), "Enfant mis à jour.")[1],
                 "#enfants")


@router.post("/enfants/{child_id}/pin")
def enfant_pin(request: Request, child_id: int, pin: str = Form(""),
               parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return _exec(request, conn, lambda: (enfants.changer_pin(conn, child_id, pin), "PIN modifié.")[1], "#enfants")


@router.post("/enfants/{child_id}/debloquer")
def enfant_debloquer(request: Request, child_id: int, parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return _exec(request, conn, lambda: (enfants.debloquer(conn, child_id), "PIN débloqué.")[1], "#enfants")


# --- Catalogue des privilèges ---------------------------------------------
@router.post("/catalogue/ajouter")
def privilege_ajouter(request: Request, nom: str = Form(""), emoji: str = Form(""), prix: int = Form(0),
                      ordre: int = Form(0), parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return _exec(request, conn, lambda: (catalogues.ajouter_privilege(conn, nom, emoji, prix, ordre),
                                         "Privilège ajouté.")[1], "#catalogue")


@router.post("/catalogue/{item_id}/modifier")
def privilege_modifier(request: Request, item_id: int, nom: str = Form(""), emoji: str = Form(""),
                       prix: int = Form(0), ordre: int = Form(0), actif: str | None = Form(None),
                       parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return _exec(request, conn, lambda: (catalogues.modifier_privilege(conn, item_id, nom, emoji, prix, _oui(actif), ordre),
                                         "Privilège mis à jour (les anciens achats gardent leur prix).")[1], "#catalogue")


# --- Catalogue des bonus ---------------------------------------------------
@router.post("/bonus/ajouter")
def bonus_ajouter(request: Request, nom: str = Form(""), emoji: str = Form(""), etoiles: int = Form(1),
                  frequence: str = Form("jour"), ordre: int = Form(0),
                  parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return _exec(request, conn, lambda: (catalogues.ajouter_bonus(conn, nom, emoji, etoiles, frequence, ordre),
                                         "Bonus ajouté.")[1], "#bonus")


@router.post("/bonus/{bonus_id}/modifier")
def bonus_modifier(request: Request, bonus_id: int, nom: str = Form(""), emoji: str = Form(""),
                   etoiles: int = Form(1), frequence: str = Form("jour"), ordre: int = Form(0),
                   actif: str | None = Form(None), parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return _exec(request, conn, lambda: (catalogues.modifier_bonus(conn, bonus_id, nom, emoji, etoiles, frequence,
                                                                   _oui(actif), ordre), "Bonus mis à jour.")[1], "#bonus")


# --- Réglages, parents, code ------------------------------------------------
@router.post("/reglages")
async def reglages(request: Request, parent=Depends(parent_actuel), conn=Depends(get_conn)):
    form = await request.form()

    def fn():
        valeurs = {}
        for cle, (mini, maxi) in CLES_REGLAGES.items():
            try:
                v = int(form.get(cle, ""))
            except ValueError:
                raise ErreurMetier(f"Valeur invalide pour {cle}.")
            if not mini <= v <= maxi:
                raise ErreurMetier(f"{cle} doit être entre {mini} et {maxi}.")
            valeurs[cle] = v
        for cle, v in valeurs.items():
            settings.set_(conn, cle, v)
        return "Réglages enregistrés."
    return _exec(request, conn, fn, "#reglages")


@router.post("/parents/{parent_id}")
def parent_renommer(request: Request, parent_id: int, nom: str = Form(""),
                    parent=Depends(parent_actuel), conn=Depends(get_conn)):
    def fn():
        if not nom.strip() or len(nom.strip()) > 40:
            raise ErreurMetier("Nom invalide.")
        conn.execute("UPDATE parents SET nom = ? WHERE id = ?", (nom.strip(), parent_id))
        return "Parent renommé."
    return _exec(request, conn, fn, "#parents")


@router.post("/code")
def code_changer(request: Request, ancien: str = Form(""), nouveau: str = Form(""),
                 parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return _exec(request, conn, lambda: (auth.changer_code(conn, ancien, nouveau), "Code parent modifié.")[1], "#code")
