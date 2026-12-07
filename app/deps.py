from urllib.parse import quote

from fastapi import Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from .db import BASE_DIR, connect
from .errors import ErreurMetier
from .services import etat as etat_service

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


def get_conn():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


class ParentRequis(Exception):
    def __init__(self, retour: str):
        self.retour = retour


def parent_actuel(request: Request, conn=Depends(get_conn)):
    """Parent identifié par le cookie du téléphone ('je suis papa / maman')."""
    pid = request.cookies.get("parent_id", "")
    row = conn.execute("SELECT * FROM parents WHERE id = ?", (pid,)).fetchone() if pid.isdigit() else None
    if not row:
        raise ParentRequis(request.url.path)
    return row


def render(request: Request, name: str, conn=None, **ctx):
    parent = None
    pid = request.cookies.get("parent_id", "")
    if conn is not None and pid.isdigit():
        parent = conn.execute("SELECT * FROM parents WHERE id = ?", (pid,)).fetchone()
    ctx.update(parent=parent, msg=request.query_params.get("m"), err=request.query_params.get("e"),
               etat=etat_service.empreinte(conn) if conn is not None else None)
    return templates.TemplateResponse(request, name, ctx)


def redirect(url: str, msg: str | None = None, err: str | None = None) -> RedirectResponse:
    sep = "&" if "?" in url else "?"
    if msg:
        url += f"{sep}m={quote(msg)}"
    elif err:
        url += f"{sep}e={quote(err)}"
    return RedirectResponse(url, status_code=303)


def erreur_vers(url: str, e: ErreurMetier) -> RedirectResponse:
    return redirect(url, err=str(e))
