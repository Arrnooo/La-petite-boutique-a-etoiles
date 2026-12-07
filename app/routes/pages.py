from datetime import date, timedelta

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse, RedirectResponse

from .. import clock
from ..deps import erreur_vers, get_conn, parent_actuel, redirect, render
from ..errors import ErreurMetier
from ..services import achats, catalogues, checklist, enfants, ledger, settings
from ..services import etat as etat_service

router = APIRouter()


@router.get("/qui")
def qui(request: Request, retour: str = "/", conn=Depends(get_conn)):
    parents = conn.execute("SELECT * FROM parents ORDER BY id").fetchall()
    return render(request, "qui.html", conn, parents=parents, retour=retour if retour.startswith("/") else "/")


@router.post("/qui")
def qui_choisir(parent_id: int = Form(...), retour: str = Form("/"), conn=Depends(get_conn)):
    if not conn.execute("SELECT 1 FROM parents WHERE id = ?", (parent_id,)).fetchone():
        return redirect("/qui", err="Parent inconnu.")
    resp = RedirectResponse(retour if retour.startswith("/") and not retour.startswith("//") else "/", status_code=303)
    resp.set_cookie("parent_id", str(parent_id), max_age=3600 * 24 * 365 * 5, httponly=True, samesite="lax")
    return resp


@router.get("/")
def accueil(request: Request, parent=Depends(parent_actuel), conn=Depends(get_conn)):
    soldes = ledger.balances(conn)
    attente = {}
    for ligne in achats.lignes_en_attente(conn):
        attente[ligne["child_id"]] = attente.get(ligne["child_id"], 0) + 1
    return render(request, "accueil.html", conn, enfants=enfants.liste(conn), soldes=soldes,
                  attente=attente, total_attente=sum(attente.values()))


@router.get("/enfant/{child_id}/boutique")
def boutique(request: Request, child_id: int, parent=Depends(parent_actuel), conn=Depends(get_conn)):
    try:
        enfant = enfants.get(conn, child_id)
    except ErreurMetier as e:
        return erreur_vers("/", e)
    # Catalogue relu à chaque ouverture : un prix modifié par un parent est toujours à jour.
    return render(request, "boutique.html", conn, enfant=enfant, solde=ledger.balance(conn, child_id),
                  articles=catalogues.privileges(conn), max_par_article=achats.MAX_PAR_ARTICLE)


@router.post("/enfant/{child_id}/boutique")
async def boutique_payer(request: Request, child_id: int, parent=Depends(parent_actuel), conn=Depends(get_conn)):
    form = await request.form()
    panier = {}
    for cle, val in form.items():
        if cle.startswith("qty_"):
            try:
                panier[int(cle[4:])] = int(val or 0)
            except ValueError:
                pass
    try:
        achats.payer(conn, child_id, str(form.get("pin", "")), panier, parent["id"])
    except ErreurMetier as e:
        return erreur_vers(f"/enfant/{child_id}/boutique", e)
    return redirect(f"/enfant/{child_id}", msg="Achat validé ! Il est « à honorer » par un parent.")


@router.get("/enfant/{child_id}")
def enfant(request: Request, child_id: int, parent=Depends(parent_actuel), conn=Depends(get_conn)):
    try:
        e = enfants.get(conn, child_id)
    except ErreurMetier as err:
        return erreur_vers("/", err)
    return render(request, "enfant.html", conn, enfant=e, solde=ledger.balance(conn, child_id),
                  epargne=ledger.balance(conn, child_id, "epargne"),
                  lignes=achats.lignes_en_attente(conn, child_id),
                  penalite_pct=settings.get_int(conn, "penalite_pct", 20))


@router.get("/enfant/{child_id}/historique")
def historique(request: Request, child_id: int, parent=Depends(parent_actuel), conn=Depends(get_conn)):
    try:
        e = enfants.get(conn, child_id)
    except ErreurMetier as err:
        return erreur_vers("/", err)
    return render(request, "historique.html", conn, enfant=e, solde=ledger.balance(conn, child_id),
                  mouvements=ledger.history(conn, child_id))


@router.post("/enfant/{child_id}/ajuster")
def ajuster(child_id: int, montant: int = Form(...), sens: str = Form("ajout"), commentaire: str = Form(""),
            parent=Depends(parent_actuel), conn=Depends(get_conn)):
    url = f"/enfant/{child_id}/historique"
    try:
        ledger.ajuster(conn, child_id, abs(montant) * (1 if sens == "ajout" else -1), commentaire, parent["id"])
    except ErreurMetier as e:
        return erreur_vers(url, e)
    return redirect(url, msg="Mouvement enregistré.")


def _date(d: str | None) -> date:
    try:
        return date.fromisoformat(d) if d else clock.today()
    except ValueError:
        return clock.today()


@router.get("/enfant/{child_id}/checklist")
def checklist_page(request: Request, child_id: int, d: str | None = None,
                   parent=Depends(parent_actuel), conn=Depends(get_conn)):
    try:
        e = enfants.get(conn, child_id)
    except ErreurMetier as err:
        return erreur_vers("/", err)
    jour = _date(d)
    t = clock.today()
    return render(request, "checklist.html", conn, enfant=e, jour=jour, items=checklist.etat(conn, child_id, jour),
                  solde=ledger.balance(conn, child_id), est_aujourdhui=(jour == t),
                  precedent=(jour - timedelta(days=1)) if jour > t - timedelta(days=checklist.JOURS_RATTRAPAGE) else None,
                  suivant=(jour + timedelta(days=1)) if jour < t else None)


@router.post("/enfant/{child_id}/checklist")
def checklist_action(child_id: int, bonus_id: int = Form(...), d: str = Form(...), action: str = Form("cocher"),
                     parent=Depends(parent_actuel), conn=Depends(get_conn)):
    url = f"/enfant/{child_id}/checklist?d={d}"
    try:
        fn = checklist.cocher if action == "cocher" else checklist.decocher
        fn(conn, child_id, bonus_id, _date(d), parent["id"])
    except ErreurMetier as e:
        return erreur_vers(url, e)
    return redirect(url)


@router.get("/achats")
def achats_page(request: Request, parent=Depends(parent_actuel), conn=Depends(get_conn)):
    return render(request, "achats.html", conn, lignes=achats.lignes_en_attente(conn),
                  penalite_pct=settings.get_int(conn, "penalite_pct", 20))


@router.post("/achats/{ligne_id}")
def achats_action(ligne_id: int, action: str = Form(...), penalite: str = Form("non"), retour: str = Form("/achats"),
                  parent=Depends(parent_actuel), conn=Depends(get_conn)):
    retour = retour if retour.startswith("/") and not retour.startswith("//") else "/achats"
    try:
        if action == "honorer":
            achats.honorer(conn, ligne_id, parent["id"])
            return redirect(retour, msg="Marqué comme honoré.")
        if action == "reporter":
            achats.reporter(conn, ligne_id, parent["id"])
            return redirect(retour, msg="Reporté : l'achat reste en attente.")
        if action == "annuler":
            comp = achats.annuler(conn, ligne_id, parent["id"], penalite == "oui")
            return redirect(retour, msg="Annulé et remboursé" + (f" (+{comp} ⭐ de compensation)." if comp else "."))
        raise ErreurMetier("Action inconnue.")
    except ErreurMetier as e:
        return erreur_vers(retour, e)


@router.get("/api/etat")
def api_etat(conn=Depends(get_conn)):
    """Empreinte de l'état, interrogée toutes les 5 s par les pages ouvertes (et l'appli Android)."""
    return JSONResponse({"v": etat_service.empreinte(conn)}, headers={"Cache-Control": "no-store"})
