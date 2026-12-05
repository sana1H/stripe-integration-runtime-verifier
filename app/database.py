from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

@contextmanager
def connect(db_path: str) -> Iterator[sqlite3.Connection]:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10, check_same_thread=False)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def initialize_database(db_path: str) -> None:
    with connect(db_path) as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            payment_intent_id TEXT NOT NULL UNIQUE,
            amount INTEGER NOT NULL,
            amount_refunded INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            fulfillment_count INTEGER NOT NULL DEFAULT 0,
            dispute_status TEXT
        );
        CREATE TABLE IF NOT EXISTS processed_events (
            event_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS fulfillment_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT NOT NULL,
            action_key TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(order_id) REFERENCES orders(id)
        );
        CREATE TABLE IF NOT EXISTS event_log (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            outcome TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        conn.execute(
            """INSERT OR IGNORE INTO orders
               (id, payment_intent_id, amount, amount_refunded, status)
               VALUES (?, ?, ?, 0, 'pending')""",
            ("order_123", "pi_123", 10000),
        )

def reset_database(db_path: str) -> None:
    with connect(db_path) as conn:
        conn.execute("DELETE FROM event_log")
        conn.execute("DELETE FROM fulfillment_actions")
        conn.execute("DELETE FROM processed_events")
        conn.execute("DELETE FROM orders")
        conn.execute(
            """INSERT INTO orders
               (id, payment_intent_id, amount, amount_refunded, status)
               VALUES (?, ?, ?, 0, 'pending')""",
            ("order_123", "pi_123", 10000),
        )
