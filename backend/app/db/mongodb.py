"""MongoDB connection handling with PyMongo (Phase 4).

How to read this file (beginner version):
- Importing this module does NOT connect to MongoDB. Nothing happens
  until FastAPI startup calls `mongo_manager.connect(...)`.
- `MongoDB.connect()` creates a PyMongo client, runs a tiny `ping`
  command to prove the server really answers, then creates any missing
  collections/indexes (existing data is never deleted or rewritten).
- `MongoDB.close()` releases the client on shutdown.
- Error messages never contain the connection string or password.

PyMongo is MongoDB's official Python driver: it turns Python dicts
into MongoDB documents over the wire protocol. We use the synchronous
client because FastAPI endpoints in this project are plain `def`
routes (FastAPI runs them in a threadpool) — Motor (async) is not used.
"""

from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

# The ten Phase 4 collections, in a sensible order. Purposes are
# documented in docs/DATABASE.md.
COLLECTIONS = [
    "users",
    "student_profiles",
    "learning_preferences",
    "learning_plans",
    "learning_sessions",
    "messages",
    "practice_questions",
    "assessment_results",
    "feedback",
    "long_term_memory",
]

# Indexes worth having from day one. An index is like a book's index:
# it makes finding documents by those fields much faster.
# Format: collection -> list of (keys, extra create_index options).
COLLECTION_INDEXES: dict[str, list[tuple[dict, dict]]] = {
    # One user_id per login identity / profile / preference / memory doc.
    "users": [
        ({"user_id": ASCENDING}, {"name": "idx_user_id", "unique": True}),
        ({"email": ASCENDING}, {"name": "idx_email", "unique": True}),
    ],
    "student_profiles": [({"user_id": ASCENDING}, {"name": "idx_user_id", "unique": True})],
    "learning_preferences": [({"user_id": ASCENDING}, {"name": "idx_user_id", "unique": True})],
    "learning_plans": [({"user_id": ASCENDING}, {"name": "idx_user_id"})],
    # Session 1 vs Session 5 lookups sort/filter by user + session number.
    "learning_sessions": [
        ({"user_id": ASCENDING, "session_number": ASCENDING}, {"name": "idx_user_session_number"})
    ],
    "messages": [
        ({"user_id": ASCENDING}, {"name": "idx_user_id"}),
        ({"session_id": ASCENDING}, {"name": "idx_session_id"}),
    ],
    "practice_questions": [
        ({"user_id": ASCENDING}, {"name": "idx_user_id"}),
        ({"session_id": ASCENDING}, {"name": "idx_session_id"}),
    ],
    "assessment_results": [
        ({"user_id": ASCENDING}, {"name": "idx_user_id"}),
        ({"session_id": ASCENDING}, {"name": "idx_session_id"}),
    ],
    "feedback": [
        ({"user_id": ASCENDING}, {"name": "idx_user_id"}),
        ({"session_id": ASCENDING}, {"name": "idx_session_id"}),
    ],
    "long_term_memory": [({"user_id": ASCENDING}, {"name": "idx_user_id", "unique": True})],
}


class DatabaseConnectionError(Exception):
    """Raised when MongoDB cannot be reached (message never includes secrets)."""


def ensure_database_structure(database: Database) -> list[str]:
    """Create missing collections and indexes. Never deletes or drops data.

    Returns the names of collections that were newly created.
    Safe to run on every startup: MongoDB ignores existing collections,
    and create_index is a no-op when the same index already exists.
    """
    existing = set(database.list_collection_names())
    created: list[str] = []
    for name in COLLECTIONS:
        if name not in existing:
            database.create_collection(name)
            created.append(name)
    for collection_name, indexes in COLLECTION_INDEXES.items():
        collection = database[collection_name]
        for keys, options in indexes:
            collection.create_index(keys, **options)
    return created


class MongoDB:
    """Owns one PyMongo client + database handle. Testable via injection."""

    def __init__(self, client_factory=MongoClient):
        # client_factory is injectable so tests can pass a fake client
        # instead of touching a real Atlas cluster.
        self._client_factory = client_factory
        self.client = None
        self.database = None
        self.db_name: str | None = None
        # One of: "not_configured", "connected", "unavailable", "disconnected"
        self.status = "not_configured"

    @property
    def is_connected(self) -> bool:
        return self.client is not None and self.database is not None and self.status == "connected"

    def connect(self, uri: str, db_name: str) -> Database:
        """Create a client, verify with ping, prepare structure. Raises DatabaseConnectionError."""
        try:
            client = self._client_factory(uri, serverSelectionTimeoutMS=5000)
        except Exception as exc:  # bad URI type etc. — do not leak uri in our message
            self.status = "unavailable"
            raise DatabaseConnectionError(
                "Could not create MongoDB client. Check MONGODB_URI format."
            ) from exc

        try:
            client.admin.command("ping")
        except Exception as exc:
            # Common causes: wrong credentials, Atlas IP allowlist, no network.
            client.close()
            self.status = "unavailable"
            raise DatabaseConnectionError(
                "MongoDB ping failed. Check Atlas credentials, IP allowlist, "
                "network access, and MONGODB_URI in backend/.env."
            ) from exc

        self.client = client
        self.db_name = db_name
        self.database = client[db_name]
        try:
            ensure_database_structure(self.database)
        except Exception as exc:
            self.status = "unavailable"
            raise DatabaseConnectionError(
                "Connected to MongoDB, but preparing collections/indexes failed."
            ) from exc
        self.status = "connected"
        return self.database

    def ping(self) -> bool:
        """True if a live ping succeeds right now. False when not connected."""
        if self.client is None:
            return False
        try:
            self.client.admin.command("ping")
            return True
        except Exception:
            return False

    def get_database(self) -> Database:
        """Return the connected database, or raise if startup did not connect."""
        if self.database is None:
            raise DatabaseConnectionError(
                "Database is not connected. See /api/health for database status."
            )
        return self.database

    def close(self) -> None:
        """Close the client (idempotent: safe to call more than once)."""
        if self.client is not None:
            self.client.close()
        self.client = None
        self.database = None
        self.db_name = None
        self.status = "disconnected"


# Single shared manager for the whole app. Created at import, but NOT
# connected at import — FastAPI's lifespan connects it at startup.
mongo_manager = MongoDB()


def get_mongo_manager() -> MongoDB:
    """FastAPI-friendly accessor for the shared manager."""
    return mongo_manager
