"""Tests for gateway keys. A fake pool stands in for Postgres."""

import asyncio
import hashlib
from datetime import datetime, timezone

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app import config
from app.api_keys import generate_key, insert_key
from app.database import open_pool
from app.main import app, get_pool, get_provider
from app.providers.fake import FakeProvider

BODY = {"messages": [{"role": "user", "content": "Hi"}]}
VALID_KEY = "valid-key"
REVOKED_KEY = "revoked-key"


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


class FakeConnection:
    def __init__(self, pool, dead=False):
        self.pool = pool
        self.dead = dead
        self.calls = []

    async def execute(self, sql, *args, timeout=None):
        if self.dead:
            raise asyncpg.ConnectionDoesNotExistError("closed")
        self.calls.append((sql, args))

    async def fetchrow(self, sql, key_hash):
        return self.pool.rows.get(key_hash)

    def terminate(self):
        self.pool.borrowed -= 1


class FakePool:
    def __init__(self):
        self.rows = {
            sha256(VALID_KEY): {"revoked_at": None},
            sha256(REVOKED_KEY): {"revoked_at": datetime.now(timezone.utc)},
        }
        self.error = None  # set this to act like a database that is down
        self.next_is_dead = False
        self.borrowed = 0
        self.acquired = 0

    async def acquire(self):
        if self.error:
            raise self.error
        self.borrowed += 1
        self.acquired += 1
        connection = FakeConnection(self, dead=self.next_is_dead)
        self.next_is_dead = False
        return connection

    async def release(self, connection, timeout=None):
        self.borrowed -= 1

    async def close(self):
        pass


@pytest.fixture
def pool():
    fake_pool = FakePool()
    app.dependency_overrides[get_pool] = lambda: fake_pool
    app.dependency_overrides[get_provider] = lambda: FakeProvider()
    yield fake_pool
    app.dependency_overrides.clear()


def post_chat(key=None):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return TestClient(app).post("/v1/chat", json=BODY, headers=headers)


def test_valid_key_is_accepted(pool):
    assert post_chat(VALID_KEY).status_code == 200


@pytest.mark.parametrize("key", [None, "wrong-key", REVOKED_KEY])
def test_bad_keys_get_the_same_401(pool, key):
    response = post_chat(key)

    assert response.status_code == 401
    assert response.json() == {"detail": "Missing or invalid API key"}
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "error",
    [ConnectionRefusedError(), TimeoutError(), asyncpg.CannotConnectNowError("x")],
)
def test_database_down_returns_503_then_recovers(pool, caplog, error):
    pool.error = error
    response = post_chat(VALID_KEY)

    assert response.status_code == 503
    assert VALID_KEY not in caplog.text

    pool.error = None
    assert post_chat(VALID_KEY).status_code == 200


def test_health_needs_no_key_or_database(pool):
    pool.error = ConnectionRefusedError()

    assert TestClient(app).get("/health").status_code == 200


def test_dead_connection_is_replaced(pool):
    pool.next_is_dead = True

    assert post_chat(VALID_KEY).status_code == 200
    assert pool.acquired == 2
    assert pool.borrowed == 0


def test_connection_is_returned_before_the_llm_call(pool):
    borrowed_during_call = []

    class CheckingProvider(FakeProvider):
        async def generate(self, messages, temperature):
            borrowed_during_call.append(pool.borrowed)
            return await super().generate(messages, temperature)

    app.dependency_overrides[get_provider] = lambda: CheckingProvider()

    assert post_chat(VALID_KEY).status_code == 200
    assert borrowed_during_call == [0]


def test_insert_sends_only_the_hash():
    connection = FakeConnection(pool=None)
    key = generate_key()

    asyncio.run(insert_key(connection, "my app", key, 60))

    [(sql, args)] = connection.calls
    assert args == ("my app", sha256(key), 60)
    assert key not in sql


@pytest.mark.parametrize(
    "url, message",
    [
        ("", "DATABASE_URL is not set"),
        ("secret-host/db", "DATABASE_URL is malformed"),
        ("mysql://user:secret@host/db", "DATABASE_URL is malformed"),
        ("postgresql://", "DATABASE_URL is malformed"),
        ("postgresql://user:secret@host:port/db", "DATABASE_URL is malformed"),
    ],
)
def test_bad_database_url_stops_startup(monkeypatch, url, message):
    monkeypatch.setattr(config, "LLM_PROVIDER", "fake")
    monkeypatch.setattr(config, "DATABASE_URL", url)

    with pytest.raises(RuntimeError, match=message) as caught:
        with TestClient(app):
            pass

    assert "secret" not in str(caught.value)


def use_fake_create_pool(monkeypatch, fake_pool):
    async def fake_create_pool(url, **settings):
        return fake_pool

    monkeypatch.setattr(asyncpg, "create_pool", fake_create_pool)


def test_startup_survives_an_outage(monkeypatch, caplog):
    fake_pool = FakePool()
    fake_pool.error = ConnectionRefusedError()
    use_fake_create_pool(monkeypatch, fake_pool)
    monkeypatch.setattr(config, "LLM_PROVIDER", "fake")
    monkeypatch.setattr(config, "DATABASE_URL", "postgresql://user:secret@host/db")

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200

    assert "Database is unavailable" in caplog.text
    assert "secret" not in caplog.text


def test_rejected_login_stops_startup(monkeypatch):
    fake_pool = FakePool()
    fake_pool.error = asyncpg.InvalidPasswordError("bad password")
    use_fake_create_pool(monkeypatch, fake_pool)

    with pytest.raises(RuntimeError, match="rejected the login"):
        asyncio.run(open_pool("postgresql://user:secret@host/db"))
