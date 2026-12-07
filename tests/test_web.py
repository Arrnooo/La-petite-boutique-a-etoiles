from app import security


def creer_enfant_et_code(client):
    r = client.post("/parametres/connexion", data={"code": "123456", "code2": "123456"})
    assert r.status_code == 303 and "param_session" in r.cookies
    r = client.post("/parametres/enfants/ajouter", data={"nom": "Lia", "pin": "1234"})
    assert r.status_code == 303 and "m=" in r.headers["location"]


def test_sans_parent_redirige_vers_choix(tmp_path, monkeypatch):
    monkeypatch.setenv("ETOILES_DB", str(tmp_path / "w.db"))
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, follow_redirects=False) as c:
        r = c.get("/")
        assert r.status_code == 303 and r.headers["location"].startswith("/qui")
        assert c.get("/qui").status_code == 200


def test_parametres_proteges(client):
    r = client.get("/parametres")
    assert r.status_code == 200 and "code parent" in r.text.lower()
    # une action sans session est refusée et n'a aucun effet
    r = client.post("/parametres/enfants/ajouter", data={"nom": "Pirate", "pin": "1234"})
    assert r.status_code == 303 and "Session" in r.headers["location"].replace("%20", " ") or "expir" in r.headers["location"]
    assert "Pirate" not in client.get("/").text


def test_parcours_complet(client):
    creer_enfant_et_code(client)
    page = client.get("/parametres")
    assert page.status_code == 200 and "Lia" in page.text
    assert client.get("/").status_code == 200

    # ajuste le solde, puis achète via la boutique
    r = client.post("/enfant/1/ajuster", data={"montant": 50, "sens": "ajout", "commentaire": "départ"})
    assert r.status_code == 303
    boutique = client.get("/enfant/1/boutique")
    assert boutique.status_code == 200 and "Choisir le goûter" in boutique.text

    r = client.post("/enfant/1/boutique", data={"qty_1": "2", "pin": "0000"})
    assert "e=" in r.headers["location"]  # mauvais PIN
    r = client.post("/enfant/1/boutique", data={"qty_1": "2", "pin": "1234"})
    assert "m=" in r.headers["location"]
    assert "30" in client.get("/").text  # 50 - 2×10 = 30

    assert "à honorer" in client.get("/achats").text.lower()
    r = client.post("/achats/1", data={"action": "annuler", "penalite": "oui"})
    assert "m=" in r.headers["location"]
    hist = client.get("/enfant/1/historique").text
    assert "Annulation" in hist and "Compensation" in hist

    r = client.post("/enfant/1/checklist", data={"bonus_id": 1, "d": __import__("app.clock", fromlist=["x"]).today().isoformat(), "action": "cocher"})
    assert r.status_code == 303 and "e=" not in r.headers["location"]


def test_session_expiree_refusee(client):
    creer_enfant_et_code(client)
    from app.db import connect
    from app.services import settings
    conn = connect()
    key = settings.get(conn, "secret_cookie")
    conn.close()
    client.cookies.set("param_session", security.make_session(key, 120, now_ts=0), path="/parametres")  # expirée
    assert "code parent" in client.get("/parametres").text.lower()
    client.cookies.set("param_session", "n'importe.quoi", path="/parametres")
    assert "code parent" in client.get("/parametres").text.lower()


def test_pages_checklist_et_historique(client):
    creer_enfant_et_code(client)
    for url in ("/enfant/1", "/enfant/1/checklist", "/enfant/1/historique", "/enfant/1/boutique", "/achats"):
        assert client.get(url).status_code == 200, url
    assert client.get("/enfant/999").status_code == 303


def test_api_etat_change_quand_les_donnees_changent(client):
    creer_enfant_et_code(client)
    v1 = client.get("/api/etat").json()["v"]
    assert client.get("/api/etat").json()["v"] == v1          # stable sans modification
    client.post("/enfant/1/ajuster", data={"montant": 5, "sens": "ajout", "commentaire": "test"})
    v2 = client.get("/api/etat").json()["v"]
    assert v2 != v1
    # une page rendue embarque l'empreinte courante (utilisée par sync.js)
    assert f'content="{v2}"' in client.get("/").text
    # pas de synchronisation automatique sur l'onglet Paramètres (formulaires en cours de saisie)
    assert 'name="etat"' not in client.get("/parametres").text
