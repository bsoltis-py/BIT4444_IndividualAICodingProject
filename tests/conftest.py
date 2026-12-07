import pytest
import os
import sys
import sqlite3
from pathlib import Path

# Ensure project root is on sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app as flask_app
@pytest.fixture
def client():
    # Use in-memory SQLite for tests
    flask_app.config['TESTING'] = True
    flask_app.config['DB_NAME'] = ':memory:'
    # Override get_db to use sqlite3
    def get_sqlite_db():
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        # Initialize schema
        schema_path = Path(__file__).parent.parent / 'db' / 'schema.sql'
        with open(schema_path) as f:
            conn.executescript(f.read())
        # Seed data
        seed_path = Path(__file__).parent.parent / 'db' / 'seed.sql'
        with open(seed_path) as f:
            conn.executescript(f.read())
        return conn
    flask_app.get_db = get_sqlite_db
    with flask_app.test_client() as client:
        yield client