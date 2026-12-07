import asyncio
import contextlib
import logging
from urllib.parse import quote

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from .db import BASE_DIR, connect, init_db
from .deps import ParentRequis
from .routes import pages, parametres
from .services import paye, sauvegarde

log = logging.getLogger("etoiles")
TICK_S = 600


def tick() -> None:
    """Tâches périodiques : paye hebdomadaire (idempotente) et sauvegarde quotidienne."""
    conn = connect()
    try:
        n = paye.verser_paye(conn)
        if n:
            log.info("Paye hebdomadaire versée à %s enfant(s)", n)
        if sauvegarde.sauvegarder(conn):
            log.info("Sauvegarde quotidienne effectuée")
    finally:
        conn.close()


async def _boucle():
    while True:
        try:
            await asyncio.to_thread(tick)
        except Exception:  # ne jamais tuer la boucle
            log.exception("Erreur dans les tâches périodiques")
        await asyncio.sleep(TICK_S)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    tache = asyncio.create_task(_boucle())
    try:
        yield
    finally:
        tache.cancel()


app = FastAPI(title="Banque à étoiles", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")
app.include_router(pages.router)
app.include_router(parametres.router)


@app.exception_handler(ParentRequis)
async def _parent_requis(request, exc: ParentRequis):
    return RedirectResponse(f"/qui?retour={quote(exc.retour)}", status_code=303)
