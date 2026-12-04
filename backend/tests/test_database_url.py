import pytest
from app.core import db as dbmod
from app.core.config import get_settings
from app.core.pgstore import PgDatabase
from app.main import check_database_url

def _settings(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    return get_settings()

def test_public_origin_refuses_in_memory_db(monkeypatch):
    s = _settings(monkeypatch, FRONTEND_ORIGIN="https://kobi.vercel.app", DATABASE_URL="mongomock://")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        check_database_url(s)

def test_localhost_allows_in_memory_db(monkeypatch):
    check_database_url(_settings(monkeypatch, FRONTEND_ORIGIN="http://localhost:5173", DATABASE_URL="mongomock://"))

def test_get_db_picks_postgres_store(monkeypatch):
    _settings(monkeypatch, DATABASE_URL="postgresql://u:p@h/x")
    dbmod.set_db(None)
    try:
        assert isinstance(dbmod.get_db(), PgDatabase)
    finally:
        dbmod.set_db(None)

def test_get_db_rejects_mongodb_url(monkeypatch):
    _settings(monkeypatch, DATABASE_URL="mongodb://localhost:27017")
    dbmod.set_db(None)
    with pytest.raises(ValueError, match="postgresql://"):
        dbmod.get_db()
    dbmod.set_db(None)
