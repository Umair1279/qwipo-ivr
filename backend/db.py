"""SQLite schema, connection helper and sample-data seeder.

Everything in the `orders` table is SAMPLE DATA for the prototype. In production
`order_service.py` would read from Qwipo's order API instead of this table.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(os.path.dirname(__file__), "..", "data", "qwipo_ivr.db"))

_write_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_id            TEXT PRIMARY KEY,
    tracking_number     TEXT NOT NULL,
    retailer_name       TEXT NOT NULL,
    retailer_phone      TEXT NOT NULL,
    hub_city            TEXT NOT NULL,
    status              TEXT NOT NULL,
    eta                 TEXT NOT NULL,
    distributor_open    INTEGER NOT NULL DEFAULT 1,
    next_delivery_date  TEXT NOT NULL DEFAULT '',
    items_summary       TEXT NOT NULL DEFAULT '',
    amount_inr          INTEGER NOT NULL DEFAULT 0,
    test_scenario       TEXT NOT NULL DEFAULT '',
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_phone ON orders(retailer_phone);

CREATE TABLE IF NOT EXISTS call_sessions (
    call_sid           TEXT PRIMARY KEY,
    caller_phone       TEXT NOT NULL,
    source             TEXT NOT NULL,
    language           TEXT NOT NULL DEFAULT 'en',
    current_state      TEXT NOT NULL,
    retry_count        INTEGER NOT NULL DEFAULT 0,
    matched_retailer   TEXT,
    latest_order_id    TEXT,
    selected_order_id  TEXT,
    path_history       TEXT NOT NULL DEFAULT '[]',
    transcript         TEXT NOT NULL DEFAULT '[]',
    outcome            TEXT NOT NULL DEFAULT 'in_progress',
    whatsapp_logged    INTEGER NOT NULL DEFAULT 0,
    whatsapp_preview   TEXT,
    last_response      TEXT,
    context            TEXT NOT NULL DEFAULT '{}',
    created_at         TEXT NOT NULL,
    ended_at           TEXT
);

CREATE TABLE IF NOT EXISTS tickets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id     TEXT UNIQUE,
    call_sid      TEXT,
    caller_phone  TEXT NOT NULL,
    retailer_name TEXT,
    order_id      TEXT,
    issue_type    TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'open',
    created_at    TEXT NOT NULL,
    resolved_at   TEXT
);

CREATE TABLE IF NOT EXISTS ops_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tts_clips (
    key        TEXT PRIMARY KEY,
    lang       TEXT NOT NULL,
    text       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS webhook_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    provider      TEXT NOT NULL,
    endpoint      TEXT NOT NULL,
    method        TEXT NOT NULL,
    request_json  TEXT NOT NULL,
    status_code   INTEGER NOT NULL,
    content_type  TEXT NOT NULL,
    response_body TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "skip_language_menu": "false",
    "simulate_after_hours": "false",
    "business_hours_start": "08:00",
    "business_hours_end": "20:00",
}

# (order_id, phone, retailer, hub, tracking, status, eta, distributor_open, next_delivery, items, amount, scenario)
SAMPLE_ORDERS = [
    ("4821", "+919848011111", "Sri Lakshmi Kirana", "Hyderabad", "QWP-HYD-8821", "out_for_delivery",
     "Today 4:30 PM", 1, "", "Aashirvaad Atta 10kg x4, Fortune Oil 1L x12", 6840,
     "Happy-path tracking + live-edit test"),
    ("5104", "+919848022222", "Balaji Super Mart", "Secunderabad", "QWP-SEC-5104", "delivered",
     "Today 11:10 AM", 1, "", "Tata Salt 1kg x50, Surf Excel 1kg x20", 9150,
     "Marked delivered, not received"),
    ("6290", "+919848033333", "Sai Ganesh Traders", "Vijayawada", "QWP-VJA-6290", "delivered",
     "Yesterday 6:45 PM", 0, "Tomorrow 9 AM", "Parle-G 800g x30, Britannia Marie x24", 4320,
     "Quantity mismatch + distributor closed"),
    ("7312", "+919848044444", "Deccan Provision Store", "Hyderabad", "QWP-HYD-7312", "packed",
     "Tomorrow 10:00 AM", 1, "", "Toor Dal 1kg x25, Sona Masoori 25kg x4", 11200,
     "Manual 4-digit order lookup"),
    ("8455", "+919848055555", "Annapurna Mini Mart", "Vijayawada", "QWP-VJA-8455", "delayed",
     "Today 7:00 PM, heavy traffic", 1, "", "Colgate 200g x36, Lifebuoy 125g x48", 5780,
     "Delay handling"),
    ("9010", "+919848066666", "Venkata Ramana Kirana", "Hyderabad", "QWP-HYD-9010", "confirmed",
     "Tomorrow 2:00 PM", 1, "", "Maggi 280g x40, Red Label Tea 500g x10", 3960,
     "Early-stage order"),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(DATABASE_PATH)), exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_conn():
    """Short-lived connection; writes are serialised with a process-wide lock."""
    with _write_lock:
        conn = _connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def seed_orders(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM orders")
    ts = now_iso()
    for o in SAMPLE_ORDERS:
        conn.execute(
            """INSERT INTO orders (order_id, retailer_phone, retailer_name, hub_city, tracking_number, status,
               eta, distributor_open, next_delivery_date, items_summary, amount_inr, test_scenario, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (*o, ts, ts),
        )


def reset_settings(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM ops_settings")
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT INTO ops_settings (key, value) VALUES (?, ?)", (k, v))


def init_db(reset: bool = False) -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        if reset:
            for t in ("call_sessions", "tickets", "webhook_log"):
                conn.execute(f"DELETE FROM {t}")
            conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('tickets', 'webhook_log')")
        if reset or conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            seed_orders(conn)
        if reset or conn.execute("SELECT COUNT(*) FROM ops_settings").fetchone()[0] == 0:
            reset_settings(conn)


def get_settings() -> dict:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM ops_settings").fetchall()
    s = dict(DEFAULT_SETTINGS)
    s.update({r["key"]: r["value"] for r in rows})
    return s


def update_settings(changes: dict) -> dict:
    with get_conn() as conn:
        for k, v in changes.items():
            if k not in DEFAULT_SETTINGS:
                continue
            conn.execute(
                "INSERT INTO ops_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (k, str(v)),
            )
    return get_settings()


def log_webhook(provider: str, endpoint: str, method: str, request: dict, status_code: int,
                content_type: str, body: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO webhook_log (provider, endpoint, method, request_json, status_code, content_type,
               response_body, created_at) VALUES (?,?,?,?,?,?,?,?)""",
            (provider, endpoint, method, json.dumps(request, ensure_ascii=False), status_code, content_type, body,
             now_iso()),
        )
        # keep the table small
        conn.execute("DELETE FROM webhook_log WHERE id NOT IN (SELECT id FROM webhook_log ORDER BY id DESC LIMIT 200)")
