"""OPTIONAL real MongoDB Atlas connection test (read-only).

This file is intentionally separate from the mocked unit tests in
test_database.py. It is SKIPPED during normal test runs.

To run it yourself (needs real credentials in backend/.env):
    $env:RUN_ATLAS_TESTS = "1"
    python -m pytest tests/test_mongodb_atlas.py -v
    $env:RUN_ATLAS_TESTS = "0"

It only pings the cluster and lists collection names — it creates,
writes, and deletes nothing.
"""

import os

import pytest

from app.core.config import get_mongodb_db_name, get_mongodb_uri, is_mongodb_configured
from app.db.mongodb import MongoDB

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_ATLAS_TESTS") != "1",
    reason="Optional Atlas test: set RUN_ATLAS_TESTS=1 with real credentials in backend/.env",
)


def test_real_atlas_ping_and_list_collections():
    assert is_mongodb_configured(), "MONGODB_URI is not configured in backend/.env"

    manager = MongoDB()
    database = manager.connect(get_mongodb_uri(), get_mongodb_db_name())
    try:
        assert manager.ping() is True
        names = database.list_collection_names()
        assert isinstance(names, list)
    finally:
        manager.close()
