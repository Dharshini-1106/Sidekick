"""Phase 4 database unit tests — NO real Atlas credentials required.

Strategy: inject a fake PyMongo client (plain Python classes below) into
MongoDB.connect(). The fakes record calls (ping, create_collection,
create_index, close) so tests can assert behaviour without any network
or real database. Nothing here reads or writes a real database.

A clearly separate optional real-Atlas test lives in
test_mongodb_atlas.py and is skipped unless RUN_ATLAS_TESTS=1.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import (
    DEFAULT_MONGODB_DB_NAME,
    get_mongodb_db_name,
    get_mongodb_uri,
    is_mongodb_configured,
)
from app.db.mongodb import (
    COLLECTIONS,
    DatabaseConnectionError,
    MongoDB,
    mongo_manager,
)
from app.main import app

# Clearly fake example URI for tests only — not a real credential.
FAKE_URI = "mongodb+srv://testuser:testpass@testcluster.example.net/"


# ---------------------------------------------------------------- fakes

class FakeAdmin:
    def __init__(self, fail=False):
        self.fail = fail
        self.commands = []

    def command(self, *args, **kwargs):
        self.commands.append(args)
        if self.fail:
            raise RuntimeError("fake ping failure")
        return {"ok": 1}


class FakeCollection:
    def __init__(self, name):
        self.name = name
        self.indexes = []

    def create_index(self, keys, **kwargs):
        self.indexes.append((keys, kwargs))
        return kwargs.get("name", "fake_index")


class FakeDatabase:
    def __init__(self, existing=()):
        self._existing = list(existing)
        self.created = []
        self.collections = {}

    def list_collection_names(self):
        return list(self._existing)

    def create_collection(self, name):
        self.created.append(name)
        self._existing.append(name)

    def __getitem__(self, name):
        if name not in self.collections:
            self.collections[name] = FakeCollection(name)
        return self.collections[name]


class FakeClient:
    def __init__(self, database=None, ping_fail=False):
        self._database = database or FakeDatabase()
        self.admin = FakeAdmin(fail=ping_fail)
        self.closed = False
        self.requested_db_names = []

    def __getitem__(self, db_name):
        self.requested_db_names.append(db_name)
        return self._database

    def close(self):
        self.closed = True


@pytest.fixture(autouse=True)
def restore_manager_state():
    """Save/restore the shared manager so tests cannot leak state."""
    saved = (mongo_manager.client, mongo_manager.database, mongo_manager.db_name, mongo_manager.status)
    yield
    mongo_manager.client, mongo_manager.database, mongo_manager.db_name, mongo_manager.status = saved


# ------------------------------------------------------------ config tests

def test_mongodb_config_defaults(monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.delenv("MONGODB_DB_NAME", raising=False)

    assert get_mongodb_uri() == ""
    assert get_mongodb_db_name() == DEFAULT_MONGODB_DB_NAME
    assert is_mongodb_configured() is False


def test_mongodb_config_reads_environment(monkeypatch):
    monkeypatch.setenv("MONGODB_URI", FAKE_URI)
    monkeypatch.setenv("MONGODB_DB_NAME", "prepmate_test")

    assert get_mongodb_uri() == FAKE_URI
    assert get_mongodb_db_name() == "prepmate_test"
    assert is_mongodb_configured() is True


def test_placeholder_uri_counts_as_not_configured():
    assert is_mongodb_configured("your_mongodb_connection_string") is False
    assert is_mongodb_configured("") is False
    assert is_mongodb_configured(FAKE_URI) is True


def test_importing_module_does_not_connect():
    # Import already happened above; a fresh manager must start unconnected.
    fresh = MongoDB()
    assert fresh.client is None
    assert fresh.database is None
    assert fresh.is_connected is False


# -------------------------------------------------------- connection tests

def test_connection_success_creates_only_missing_collections():
    existing = ["users", "feedback"]  # these two already exist
    fake_db = FakeDatabase(existing=existing)
    fake_client = FakeClient(database=fake_db)
    manager = MongoDB(client_factory=lambda uri, **kw: fake_client)

    database = manager.connect(FAKE_URI, "prepmate_db")

    assert database is fake_db
    assert fake_client.requested_db_names == ["prepmate_db"]
    assert fake_client.admin.commands == [("ping",)]
    # Only the 8 missing collections were created; nothing was dropped.
    assert sorted(fake_db.created) == sorted(set(COLLECTIONS) - set(existing))
    # Indexes were requested for every collection.
    for name in COLLECTIONS:
        assert fake_db.collections[name].indexes, f"no index created for {name}"
    assert manager.is_connected is True
    assert manager.status == "connected"


def test_connection_failure_when_client_factory_raises():
    def bad_factory(uri, **kwargs):
        raise RuntimeError("cannot build client")

    manager = MongoDB(client_factory=bad_factory)

    with pytest.raises(DatabaseConnectionError) as excinfo:
        manager.connect(FAKE_URI, "prepmate_db")

    # The password from the URI must never appear in our error message.
    assert "testpass" not in str(excinfo.value)
    assert manager.client is None
    assert manager.status == "unavailable"


def test_connection_failure_when_ping_fails_closes_client():
    fake_client = FakeClient(ping_fail=True)
    manager = MongoDB(client_factory=lambda uri, **kw: fake_client)

    with pytest.raises(DatabaseConnectionError) as excinfo:
        manager.connect(FAKE_URI, "prepmate_db")

    assert "testpass" not in str(excinfo.value)
    assert fake_client.closed is True  # failed client was cleaned up
    assert manager.client is None
    assert manager.status == "unavailable"


def test_client_cleanup_close_is_idempotent():
    fake_client = FakeClient()
    manager = MongoDB(client_factory=lambda uri, **kw: fake_client)
    manager.connect(FAKE_URI, "prepmate_db")

    manager.close()
    assert fake_client.closed is True
    assert manager.client is None
    assert manager.database is None
    assert manager.status == "disconnected"

    manager.close()  # second call must not raise
    assert manager.status == "disconnected"


def test_get_database_before_connect_raises_clear_error():
    manager = MongoDB()
    with pytest.raises(DatabaseConnectionError):
        manager.get_database()


# ------------------------------------------------------------- health tests

def test_health_reports_connected_database(monkeypatch):
    fake_client = FakeClient()
    monkeypatch.setattr(mongo_manager, "client", fake_client)
    monkeypatch.setattr(mongo_manager, "database", fake_client._database)
    monkeypatch.setattr(mongo_manager, "status", "connected")

    response = TestClient(app).get("/api/health")

    assert response.status_code == 200
    data = response.json()
    assert data["database"] == "connected"
    assert data["status"] == "healthy"
    assert "testpass" not in response.text
    assert FAKE_URI not in response.text


def test_health_reports_unavailable_database(monkeypatch):
    monkeypatch.setattr(mongo_manager, "client", None)
    monkeypatch.setattr(mongo_manager, "database", None)
    monkeypatch.setattr(mongo_manager, "status", "unavailable")
    monkeypatch.setenv("MONGODB_URI", FAKE_URI)

    response = TestClient(app).get("/api/health")

    data = response.json()
    assert data["database"] == "unavailable"
    assert data["status"] == "degraded"


def test_health_reports_not_configured_without_uri(monkeypatch):
    monkeypatch.setattr(mongo_manager, "client", None)
    monkeypatch.setattr(mongo_manager, "database", None)
    monkeypatch.setattr(mongo_manager, "status", "not_configured")
    monkeypatch.delenv("MONGODB_URI", raising=False)

    response = TestClient(app).get("/api/health")

    data = response.json()
    assert data["database"] == "not_configured"
    assert data["status"] == "degraded"


def test_lifespan_without_uri_starts_and_cleans_up(monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.setattr(mongo_manager, "client", None)
    monkeypatch.setattr(mongo_manager, "database", None)
    monkeypatch.setattr(mongo_manager, "status", "not_configured")

    # Using TestClient as a context manager runs lifespan startup/shutdown.
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["database"] == "not_configured"

    # After shutdown the manager must be cleaned up, not left "connected".
    assert mongo_manager.client is None
    assert mongo_manager.database is None
    assert mongo_manager.status == "disconnected"
