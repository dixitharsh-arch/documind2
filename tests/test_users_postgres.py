import os
import uuid

import pytest

from app import main as main_module
from app.auth.users import UserStore, is_postgres

URL = os.getenv("TEST_DATABASE_URL")
needs_postgres = pytest.mark.skipif(not URL, reason="set TEST_DATABASE_URL to test PostgreSQL")


def test_is_postgres_recognises_urls():
    assert is_postgres("postgresql://u:p@host:5432/db")
    assert is_postgres("postgres://u:p@host/db")
    assert not is_postgres("data/users.db")
    assert not is_postgres(":memory:")


def test_database_url_wins_over_the_sqlite_path(monkeypatch):
    chosen = []
    monkeypatch.setattr(main_module, "UserStore", lambda target: chosen.append(target))
    monkeypatch.setattr(main_module, "_users", None)
    monkeypatch.setenv("DOCUMIND_DB", "some/file.db")

    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db/documind")
    main_module.get_users()
    monkeypatch.setattr(main_module, "_users", None)
    monkeypatch.delenv("DATABASE_URL")
    main_module.get_users()

    assert chosen == ["postgresql://u:p@db/documind", "some/file.db"]


@pytest.fixture
def scoped_url():
    """A private schema, so these tests never touch real accounts."""
    import psycopg

    schema = "test_" + uuid.uuid4().hex[:8]
    with psycopg.connect(URL, autocommit=True) as admin:
        admin.execute(f"CREATE SCHEMA {schema}")
    separator = "&" if "?" in URL else "?"
    yield f"{URL}{separator}options=-c%20search_path%3D{schema}"
    with psycopg.connect(URL, autocommit=True) as admin:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")


@needs_postgres
def test_create_and_find(scoped_url):
    store = UserStore(scoped_url)
    user_id = store.create("  Ann@Example.com ", "hash-1")
    assert isinstance(user_id, int)
    assert store.find("ann@example.com") == (user_id, "hash-1")
    assert store.find("ANN@example.com") == (user_id, "hash-1")


@needs_postgres
def test_duplicate_email_returns_none(scoped_url):
    store = UserStore(scoped_url)
    assert store.create("ann@example.com", "hash-1") is not None
    assert store.create("ANN@example.com", "hash-2") is None


@needs_postgres
def test_unknown_email_returns_none(scoped_url):
    assert UserStore(scoped_url).find("nobody@example.com") is None


@needs_postgres
def test_ids_are_distinct_and_accounts_survive_a_restart(scoped_url):
    first = UserStore(scoped_url)
    a = first.create("a@example.com", "h")
    b = first.create("b@example.com", "h")
    assert a != b

    second = UserStore(scoped_url)  # a new object, like a restarted server
    assert second.find("a@example.com") == (a, "h")
