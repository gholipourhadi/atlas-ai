"""Durable, idempotent event ledger for SQLite or PostgreSQL."""
from contextlib import contextmanager
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    pipeline TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('accepted', 'rejected')),
    reasons TEXT NOT NULL,
    records INTEGER,
    invalid_records INTEGER,
    latency_ms REAL
)
"""
QUARANTINE = """
CREATE TABLE IF NOT EXISTS quarantine (
    message_key TEXT PRIMARY KEY,
    reason TEXT NOT NULL
)
"""

class EventConflict(Exception):
    """An event ID has already been used with a different payload."""

class Store:
    def __init__(self, url: str):
        self.url = url
        self.postgres = url.startswith(("postgresql://", "postgres://"))
        if not self.postgres and not url.startswith("sqlite:///"):
            raise ValueError("Database URL must use SQLite or PostgreSQL")

    @contextmanager
    def connect(self):
        if self.postgres:
            import psycopg
            conn = psycopg.connect(self.url, connect_timeout=3)
        else:
            conn = sqlite3.connect(self.url.removeprefix("sqlite:///"), timeout=5)
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def sql(self, sql):
        return sql.replace("?", "%s") if self.postgres else sql

    def initialize(self):
        with self.connect() as conn:
            conn.execute(SCHEMA)
            conn.execute(QUARANTINE)

    def ping(self):
        with self.connect() as conn:
            return conn.execute("SELECT 1").fetchone()[0] == 1

    def record(self, row: dict):
        columns = ("event_id", "fingerprint", "pipeline", "occurred_at", "status",
                   "reasons", "records", "invalid_records", "latency_ms")
        values = tuple(json.dumps(row[key]) if key == "reasons" else row[key] for key in columns)
        with self.connect() as conn:
            cursor = conn.execute(self.sql(
                f"INSERT INTO events ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)}) "
                "ON CONFLICT(event_id) DO NOTHING"), values)
            inserted = cursor.rowcount == 1
            existing = conn.execute(self.sql(
                "SELECT fingerprint, status, reasons FROM events WHERE event_id=?"),
                (row["event_id"],)).fetchone()
            if existing[0] != row["fingerprint"]:
                raise EventConflict("Event ID already exists with different content")
            return {"event_id": row["event_id"], "status": existing[1],
                    "reasons": json.loads(existing[2]), "duplicate": not inserted}

    def quarantine(self, key: str, reason: str):
        with self.connect() as conn:
            cursor = conn.execute(self.sql(
                "INSERT INTO quarantine(message_key,reason) VALUES (?,?) "
                "ON CONFLICT(message_key) DO NOTHING"), (key, reason))
            return cursor.rowcount == 1

    def summary(self):
        with self.connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) FROM events GROUP BY status").fetchall()
            quarantined = conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0]
        counts = {"accepted": 0, "rejected": 0, "quarantined": quarantined}
        counts.update(dict(rows))
        return counts

    def receipt(self, event_id: str):
        with self.connect() as conn:
            row = conn.execute(self.sql(
                "SELECT status, reasons FROM events WHERE event_id=?"), (event_id,)).fetchone()
        if row is None:
            return None
        return {"event_id": event_id, "status": row[0], "reasons": json.loads(row[1])}

    def latency_history(self, pipeline: str, limit: int = 100):
        """Most recent accepted latency observations in deterministic time order."""
        if not 1 <= limit <= 500:
            raise ValueError("Invalid history limit")
        with self.connect() as conn:
            rows = conn.execute(self.sql(
                "SELECT latency_ms FROM events WHERE pipeline=? AND status='accepted' "
                "AND latency_ms IS NOT NULL AND latency_ms>=0 "
                "ORDER BY occurred_at DESC, event_id DESC LIMIT ?"),
                (pipeline, limit)).fetchall()
        return [float(row[0]) for row in reversed(rows)]
