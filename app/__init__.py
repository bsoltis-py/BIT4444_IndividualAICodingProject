# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

# Import core packages
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Import Flask 
from flask import Flask

# Inject Flask magic
app = Flask(__name__)

# Load configuration
app.config.from_object('app.config')

# Set secret key for sessions
app.secret_key = app.config.get('SECRET_KEY')

# Database helper
import pymysql
import sqlite3
from pathlib import Path

def get_db():
    # Use persistent connection stored on app to avoid reinitializing per request
    if hasattr(app, '_db_conn'):
        return app._db_conn
    # If testing with in-memory SQLite, set up schema and seed once
    if app.config.get('DB_NAME') == ':memory:':
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        # Load schema
        schema_path = Path(__file__).parent.parent / 'db' / 'schema_sqlite.sql'
        with open(schema_path) as f:
            conn.executescript(f.read())
        # Load seed data
        seed_path = Path(__file__).parent.parent / 'db' / 'seed.sql'
        with open(seed_path) as f:
            conn.executescript(f.read())
        app._db_conn = conn
        return conn
    # Default MySQL connection
    conn = pymysql.connect(
        host=app.config['DB_HOST'],
        port=app.config['DB_PORT'],
        user=app.config['DB_USER'],
        password=app.config['DB_PASSWORD'],
        database=app.config['DB_NAME'],
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )
    app._db_conn = conn
    return conn

# Import routing to render the pages
from app import views
