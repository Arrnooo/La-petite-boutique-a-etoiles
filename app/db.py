"""Accès SQLite : connexion, transactions, schéma."""
import contextlib
import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def db_path() -> Path:
    return Path(os.environ.get("ETOILES_DB", BASE_DIR / "data" / "etoiles.db"))


def backup_dir() -> Path:
    return Path(os.environ.get("ETOILES_BACKUP_DIR", db_path().parent / "backups"))


SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    cle    TEXT PRIMARY KEY,
    valeur TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS parents (
    id  INTEGER PRIMARY KEY,
    nom TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS children (
    id             INTEGER PRIMARY KEY,
    nom            TEXT NOT NULL,
    pin_hash       TEXT NOT NULL,
    essais_rates   INTEGER NOT NULL DEFAULT 0,
    bloque_jusqu_a TEXT,
    actif          INTEGER NOT NULL DEFAULT 1,
    cree_le        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS accounts (
    id       INTEGER PRIMARY KEY,
    child_id INTEGER NOT NULL REFERENCES children(id),
    type     TEXT NOT NULL CHECK (type IN ('courant', 'epargne')),
    UNIQUE (child_id, type)
);

-- Le registre est la seule source de vérité des soldes. Jamais modifié ni supprimé.
CREATE TABLE IF NOT EXISTS ledger (
    id          INTEGER PRIMARY KEY,
    account_id  INTEGER NOT NULL REFERENCES accounts(id),
    montant     INTEGER NOT NULL CHECK (montant <> 0),
    type        TEXT NOT NULL,
    commentaire TEXT NOT NULL DEFAULT '',
    parent_id   INTEGER REFERENCES parents(id),
    ligne_id    INTEGER,
    cree_le     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ledger_account ON ledger(account_id);

CREATE TRIGGER IF NOT EXISTS ledger_no_update BEFORE UPDATE ON ledger
BEGIN SELECT RAISE(ABORT, 'ledger immuable'); END;
CREATE TRIGGER IF NOT EXISTS ledger_no_delete BEFORE DELETE ON ledger
BEGIN SELECT RAISE(ABORT, 'ledger immuable'); END;

CREATE TABLE IF NOT EXISTS catalog_items (
    id    INTEGER PRIMARY KEY,
    nom   TEXT NOT NULL,
    emoji TEXT NOT NULL DEFAULT '',
    prix  INTEGER NOT NULL CHECK (prix >= 0),
    actif INTEGER NOT NULL DEFAULT 1,
    ordre INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS bonus_items (
    id        INTEGER PRIMARY KEY,
    nom       TEXT NOT NULL,
    emoji     TEXT NOT NULL DEFAULT '',
    etoiles   INTEGER NOT NULL CHECK (etoiles > 0),
    frequence TEXT NOT NULL CHECK (frequence IN ('jour', 'weekend')),
    actif     INTEGER NOT NULL DEFAULT 1,
    ordre     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS purchases (
    id       INTEGER PRIMARY KEY,
    child_id INTEGER NOT NULL REFERENCES children(id),
    total    INTEGER NOT NULL,
    cree_le  TEXT NOT NULL
);

-- Une ligne = un exemplaire d'un article (2 goûters = 2 lignes), pour honorer/annuler chacun.
CREATE TABLE IF NOT EXISTS purchase_lines (
    id          INTEGER PRIMARY KEY,
    purchase_id INTEGER NOT NULL REFERENCES purchases(id),
    item_id     INTEGER,
    nom         TEXT NOT NULL,
    emoji       TEXT NOT NULL DEFAULT '',
    prix_fige   INTEGER NOT NULL,
    statut      TEXT NOT NULL DEFAULT 'a_honorer'
                CHECK (statut IN ('a_honorer', 'reporte', 'honore', 'annule')),
    penalite    INTEGER NOT NULL DEFAULT 0,
    parent_id   INTEGER REFERENCES parents(id),
    maj_le      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS checklist_log (
    child_id INTEGER NOT NULL REFERENCES children(id),
    bonus_id INTEGER NOT NULL REFERENCES bonus_items(id),
    date     TEXT NOT NULL,
    etoiles  INTEGER NOT NULL,
    UNIQUE (child_id, bonus_id, date)
);

CREATE TABLE IF NOT EXISTS paye_log (
    child_id INTEGER NOT NULL REFERENCES children(id),
    semaine  TEXT NOT NULL,
    UNIQUE (child_id, semaine)
);
"""


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Une connexion par requête, jamais partagée : check_same_thread=False évite l'erreur entre le thread de dépendance et celui du handler.
    conn = sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextlib.contextmanager
def tx(conn: sqlite3.Connection):
    """Transaction atomique (verrou d'écriture pris dès le début)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def init_db() -> None:
    from .seed import seed_if_empty

    conn = connect()
    try:
        conn.executescript(SCHEMA)
        seed_if_empty(conn)
    finally:
        conn.close()
