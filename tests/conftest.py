import pytest

from app import db


@pytest.fixture()
def conn(tmp_path, monkeypatch):
    monkeypatch.setenv("ETOILES_DB", str(tmp_path / "test.db"))
    db.init_db()
    c = db.connect()
    yield c
    c.close()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ETOILES_DB", str(tmp_path / "web.db"))
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, follow_redirects=False) as c:
        c.cookies.set("parent_id", "1")
        yield c
