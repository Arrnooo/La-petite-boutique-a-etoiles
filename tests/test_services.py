import sqlite3
from datetime import date, timedelta

import pytest

from app import clock
from app.db import tx
from app.errors import ErreurMetier
from app.services import achats, auth, checklist, enfants, ledger, paye, sauvegarde, settings


def nouvel_enfant(conn, nom="Lia", pin="1234", solde=0):
    cid = enfants.creer(conn, nom, pin)
    if solde:
        with tx(conn):
            ledger.add_entry(conn, cid, solde, "ajustement", "départ", 1)
    return cid


def article(conn, nom="Goûter", prix=20):
    return conn.execute("INSERT INTO catalog_items(nom, prix) VALUES (?, ?)", (nom, prix)).lastrowid


# --- registre -------------------------------------------------------------
def test_ledger_immuable(conn):
    cid = nouvel_enfant(conn, solde=10)
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("UPDATE ledger SET montant = 999")
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("DELETE FROM ledger")
    assert ledger.balance(conn, cid) == 10


def test_pas_de_decouvert(conn):
    cid = nouvel_enfant(conn, solde=5)
    with pytest.raises(ErreurMetier):
        with tx(conn):
            ledger.add_entry(conn, cid, -6, "ajustement", "x", 1)
    assert ledger.balance(conn, cid) == 5


def test_ajustement_commentaire_obligatoire(conn):
    cid = nouvel_enfant(conn)
    with pytest.raises(ErreurMetier):
        ledger.ajuster(conn, cid, 3, "  ", 1)
    ledger.ajuster(conn, cid, 3, "bravo", 1)
    assert ledger.balance(conn, cid) == 3


def test_releve_solde_apres(conn):
    cid = nouvel_enfant(conn, solde=10)
    ledger.ajuster(conn, cid, -4, "test", 1)
    h = ledger.history(conn, cid)
    assert [m["montant"] for m in h] == [-4, 10]
    assert [m["solde_apres"] for m in h] == [6, 10]


# --- PIN ------------------------------------------------------------------
def test_pin_verrouillage_apres_3_essais(conn):
    cid = nouvel_enfant(conn)
    for _ in range(3):
        with pytest.raises(ErreurMetier):
            enfants.verifier_pin(conn, cid, "0000")
    with pytest.raises(ErreurMetier, match="bloqué"):
        enfants.verifier_pin(conn, cid, "1234")  # même le bon PIN est refusé
    enfants.debloquer(conn, cid)
    enfants.verifier_pin(conn, cid, "1234")


def test_pin_bon_remet_compteur_a_zero(conn):
    cid = nouvel_enfant(conn)
    with pytest.raises(ErreurMetier):
        enfants.verifier_pin(conn, cid, "0000")
    enfants.verifier_pin(conn, cid, "1234")
    assert enfants.get(conn, cid)["essais_rates"] == 0


def test_pin_format(conn):
    with pytest.raises(ErreurMetier):
        enfants.creer(conn, "X", "12a4")
    with pytest.raises(ErreurMetier):
        enfants.creer(conn, "X", "123")


# --- achats ---------------------------------------------------------------
def test_paiement_panier_plusieurs_articles(conn):
    cid = nouvel_enfant(conn, solde=100)
    a, b = article(conn, "A", 20), article(conn, "B", 30)
    pid = achats.payer(conn, cid, "1234", {a: 2, b: 1}, 1)
    assert ledger.balance(conn, cid) == 30
    lignes = achats.lignes_en_attente(conn, cid)
    assert len(lignes) == 3 and all(l["statut"] == "a_honorer" for l in lignes)
    assert conn.execute("SELECT total FROM purchases WHERE id=?", (pid,)).fetchone()[0] == 70


def test_paiement_refuse_solde_insuffisant(conn):
    cid = nouvel_enfant(conn, solde=10)
    a = article(conn, prix=20)
    with pytest.raises(ErreurMetier, match="insuffisant"):
        achats.payer(conn, cid, "1234", {a: 1}, 1)
    assert ledger.balance(conn, cid) == 10
    assert conn.execute("SELECT COUNT(*) FROM purchases").fetchone()[0] == 0


def test_paiement_mauvais_pin_ne_debite_pas(conn):
    cid = nouvel_enfant(conn, solde=50)
    a = article(conn, prix=20)
    with pytest.raises(ErreurMetier, match="PIN"):
        achats.payer(conn, cid, "9999", {a: 1}, 1)
    assert ledger.balance(conn, cid) == 50


def test_prix_fige_apres_modification_du_catalogue(conn):
    cid = nouvel_enfant(conn, solde=50)
    a = article(conn, prix=20)
    achats.payer(conn, cid, "1234", {a: 1}, 1)
    conn.execute("UPDATE catalog_items SET prix = 99 WHERE id = ?", (a,))
    ligne = achats.lignes_en_attente(conn, cid)[0]
    assert ligne["prix_fige"] == 20


def test_article_inactif_refuse(conn):
    cid = nouvel_enfant(conn, solde=50)
    a = article(conn)
    conn.execute("UPDATE catalog_items SET actif = 0 WHERE id = ?", (a,))
    with pytest.raises(ErreurMetier):
        achats.payer(conn, cid, "1234", {a: 1}, 1)


def test_honorer_et_reporter(conn):
    cid = nouvel_enfant(conn, solde=50)
    a = article(conn)
    achats.payer(conn, cid, "1234", {a: 1}, 1)
    lid = achats.lignes_en_attente(conn, cid)[0]["id"]
    achats.reporter(conn, lid, 2)
    assert achats.lignes_en_attente(conn, cid)[0]["statut"] == "reporte"
    assert ledger.balance(conn, cid) == 30  # report = aucun mouvement
    achats.honorer(conn, lid, 2)
    assert achats.lignes_en_attente(conn, cid) == []
    with pytest.raises(ErreurMetier):
        achats.honorer(conn, lid, 2)


def test_annulation_sans_penalite(conn):
    cid = nouvel_enfant(conn, solde=50)
    a = article(conn, prix=20)
    achats.payer(conn, cid, "1234", {a: 1}, 1)
    lid = achats.lignes_en_attente(conn, cid)[0]["id"]
    assert achats.annuler(conn, lid, 1, avec_penalite=False) == 0
    assert ledger.balance(conn, cid) == 50


def test_annulation_avec_penalite_arrondie_au_superieur(conn):
    cid = nouvel_enfant(conn, solde=50)
    a = article(conn, prix=22)  # 20 % de 22 = 4,4 -> 5
    achats.payer(conn, cid, "1234", {a: 1}, 1)
    lid = achats.lignes_en_attente(conn, cid)[0]["id"]
    assert achats.annuler(conn, lid, 1, avec_penalite=True) == 5
    assert ledger.balance(conn, cid) == 50 + 5
    with pytest.raises(ErreurMetier):
        achats.annuler(conn, lid, 1, avec_penalite=True)  # pas de double remboursement
    assert ledger.balance(conn, cid) == 55


def test_prix_zero_ne_cree_pas_de_mouvement(conn):
    cid = nouvel_enfant(conn, solde=5)
    a = article(conn, prix=0)
    achats.payer(conn, cid, "1234", {a: 1}, 1)
    lid = achats.lignes_en_attente(conn, cid)[0]["id"]
    achats.annuler(conn, lid, 1, avec_penalite=True)
    assert ledger.balance(conn, cid) == 5


# --- checklist ------------------------------------------------------------
def _item(conn, freq="jour"):
    return conn.execute("SELECT id FROM bonus_items WHERE frequence = ? ORDER BY id", (freq,)).fetchone()[0]


def test_checklist_anti_doublon(conn):
    cid = nouvel_enfant(conn)
    b = _item(conn)
    checklist.cocher(conn, cid, b, clock.today(), 1)
    with pytest.raises(ErreurMetier, match="Déjà"):
        checklist.cocher(conn, cid, b, clock.today(), 1)
    assert ledger.balance(conn, cid) == 1


def test_checklist_weekend_uniquement_sam_dim(conn):
    cid = nouvel_enfant(conn)
    b = _item(conn, "weekend")
    t = clock.today()
    jours = [t - timedelta(days=i) for i in range(7)]
    semaine = next(d for d in jours if d.weekday() < 5)
    weekend = next(d for d in jours if d.weekday() >= 5)
    with pytest.raises(ErreurMetier):
        checklist.cocher(conn, cid, b, semaine, 1)
    checklist.cocher(conn, cid, b, weekend, 1)


def test_checklist_dates_limites(conn):
    cid = nouvel_enfant(conn)
    b = _item(conn)
    with pytest.raises(ErreurMetier):
        checklist.cocher(conn, cid, b, clock.today() + timedelta(days=1), 1)
    with pytest.raises(ErreurMetier):
        checklist.cocher(conn, cid, b, clock.today() - timedelta(days=30), 1)


def test_checklist_correction_par_ecriture_inverse(conn):
    cid = nouvel_enfant(conn)
    b = _item(conn)
    checklist.cocher(conn, cid, b, clock.today(), 1)
    checklist.decocher(conn, cid, b, clock.today(), 1)
    assert ledger.balance(conn, cid) == 0
    assert conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] == 2  # l'historique garde les deux lignes
    checklist.cocher(conn, cid, b, clock.today(), 1)  # re-cochable
    assert ledger.balance(conn, cid) == 1


# --- paye -----------------------------------------------------------------
def test_paye_une_seule_fois_par_semaine(conn):
    cid = nouvel_enfant(conn)
    lundi = date(2026, 12, 14)
    assert paye.verser_paye(conn, lundi) == 1
    assert paye.verser_paye(conn, lundi) == 0
    assert paye.verser_paye(conn, date(2026, 12, 18)) == 0  # même semaine ISO
    assert paye.verser_paye(conn, date(2026, 12, 21)) == 1  # semaine suivante
    assert ledger.balance(conn, cid) == 4


def test_paye_pas_retroactive_a_la_creation(conn):
    cid = nouvel_enfant(conn)
    assert paye.verser_paye(conn, clock.today()) == 0  # créé cette semaine : pas de paye immédiate
    assert ledger.balance(conn, cid) == 0


def test_paye_desactivable_et_enfant_inactif(conn):
    cid = nouvel_enfant(conn)
    futur = clock.today() + timedelta(days=14)
    settings.set_(conn, "paye_hebdo", 0)
    assert paye.verser_paye(conn, futur) == 0
    settings.set_(conn, "paye_hebdo", 2)
    enfants.modifier(conn, cid, "Lia", actif=False)
    assert paye.verser_paye(conn, futur) == 0


# --- code parent ----------------------------------------------------------
def test_code_parent(conn):
    assert not auth.code_defini(conn)
    with pytest.raises(ErreurMetier):
        auth.definir_code(conn, "1234")
    auth.definir_code(conn, "123456")
    auth.verifier_code(conn, "123456")
    for _ in range(3):
        with pytest.raises(ErreurMetier):
            auth.verifier_code(conn, "000000")
    with pytest.raises(ErreurMetier, match="Trop"):
        auth.verifier_code(conn, "123456")


def test_sauvegarde_quotidienne(conn, tmp_path, monkeypatch):
    monkeypatch.setenv("ETOILES_BACKUP_DIR", str(tmp_path / "bk"))
    assert sauvegarde.sauvegarder(conn) is True
    assert sauvegarde.sauvegarder(conn) is False  # une seule par jour
    assert len(list((tmp_path / "bk").glob("*.db"))) == 1
