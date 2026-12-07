import pytest
import os
import sys
import sqlite3
from pathlib import Path

# Ensure project root is on sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app as flask_app

# Persistent in‑memory SQLite connection for the whole test session
_sqlite_conn: sqlite3.Connection | None = None

def _init_sqlite_db() -> sqlite3.Connection:
    global _sqlite_conn
    if _sqlite_conn is None:
        _sqlite_conn = sqlite3.connect(':memory:')
        _sqlite_conn.row_factory = sqlite3.Row
        # Initialize schema (SQLite‑compatible)
        schema_path = Path(__file__).parent.parent / 'db' / 'schema_sqlite.sql'
        with open(schema_path) as f:
            _sqlite_conn.executescript(f.read())
        # Seed data
        seed_path = Path(__file__).parent.parent / 'db' / 'seed.sql'
        with open(seed_path) as f:
            _sqlite_conn.executescript(f.read())
    return _sqlite_conn

@pytest.fixture
def client():
    # Use in‑memory SQLite for tests
    flask_app.config['TESTING'] = True
    flask_app.config['DB_NAME'] = ':memory:'
    # Override get_db to return the persistent connection
    def get_sqlite_db():
        return _init_sqlite_db()
    flask_app.get_db = get_sqlite_db
    # Ensure view modules use the same overridden get_db
    import app.views as _views
    _views.get_db = get_sqlite_db
    import app as _app_pkg
    _app_pkg.get_db = get_sqlite_db
    with flask_app.test_client() as client:
        yield client