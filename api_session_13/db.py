import sqlite3
from pathlib import Path

from flask import current_app, g


SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    location_code TEXT NOT NULL,
    sku TEXT NOT NULL,
    lot_code TEXT NOT NULL,
    expires_on TEXT NOT NULL,
    quantity_received INTEGER NOT NULL CHECK (quantity_received > 0),
    created_at TEXT NOT NULL,
    UNIQUE (account_id, location_code, sku, lot_code)
);
CREATE INDEX IF NOT EXISTS batch_expiry ON batches (account_id, expires_on, id);

CREATE TABLE IF NOT EXISTS api_events (
    id INTEGER PRIMARY KEY,
    requested_at INTEGER NOT NULL,
    account_id TEXT,
    method TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    status INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    had_due_batches INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS event_time ON api_events (requested_at);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], timeout=5)
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    app.teardown_appcontext(close_db)
    with app.app_context():
        db = get_db()
        db.execute("PRAGMA journal_mode = WAL").fetchone()
        db.executescript(SCHEMA)
