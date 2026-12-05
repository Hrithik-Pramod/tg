"""SQLite storage: orders as JSON documents + key/value settings."""
import json
import sqlite3
import threading
import time

from . import config

_lock = threading.Lock()
_conn = sqlite3.connect(config.DATA_DIR / "blago.db", check_same_thread=False)
_conn.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, data TEXT NOT NULL, created_at REAL, updated_at REAL)")
_conn.execute("CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
_conn.commit()


def list_orders(limit: int = 200) -> list[dict]:
    with _lock:
        rows = _conn.execute("SELECT data FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [json.loads(r[0]) for r in rows]


def get_order(order_id: str) -> dict | None:
    with _lock:
        row = _conn.execute("SELECT data FROM orders WHERE id = ?", (order_id,)).fetchone()
    return json.loads(row[0]) if row else None


def save_order(order: dict) -> tuple[dict | None, dict]:
    """Upsert. Returns (previous, current)."""
    with _lock:
        row = _conn.execute("SELECT data FROM orders WHERE id = ?", (order["id"],)).fetchone()
        prev = json.loads(row[0]) if row else None
        now = time.time()
        _conn.execute(
            "INSERT INTO orders (id, data, created_at, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            (order["id"], json.dumps(order, ensure_ascii=False), (order.get("createdAt") or now * 1000) / 1000, now),
        )
        _conn.commit()
    return prev, order


def clear_orders() -> None:
    with _lock:
        _conn.execute("DELETE FROM orders")
        _conn.commit()


def get_kv(key: str, default=None):
    with _lock:
        row = _conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def set_kv(key: str, value) -> None:
    with _lock:
        _conn.execute(
            "INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )
        _conn.commit()
