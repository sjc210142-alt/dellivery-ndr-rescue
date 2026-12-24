import contextlib
import json
import sqlite3
import time
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
 id TEXT PRIMARY KEY, tenant TEXT NOT NULL, awb TEXT NOT NULL,
 event_id TEXT NOT NULL, brand TEXT NOT NULL, reason TEXT NOT NULL,
 language TEXT NOT NULL, status TEXT NOT NULL, state TEXT NOT NULL,
 created REAL NOT NULL, updated REAL NOT NULL, resolved_at REAL,
 reminder_sent INTEGER NOT NULL DEFAULT 0, customer_replied INTEGER NOT NULL DEFAULT 0,
 UNIQUE(tenant, awb, event_id)
);
CREATE TABLE IF NOT EXISTS messages (
 id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
 role TEXT NOT NULL, text TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS timeline (
 id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
 kind TEXT NOT NULL, detail TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS operations (
 id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, action TEXT NOT NULL,
 payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
 attempts INTEGER NOT NULL DEFAULT 0, error_code TEXT, created REAL NOT NULL,
 completed REAL, UNIQUE(conversation_id, id)
);
CREATE TABLE IF NOT EXISTS rate_slots (tenant TEXT PRIMARY KEY, next_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS demo_shipments (awb TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS demo_writes (id TEXT PRIMARY KEY, response TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dedup_messages (
 conversation_id TEXT NOT NULL, request_id TEXT NOT NULL, response TEXT NOT NULL,
 PRIMARY KEY (conversation_id, request_id)
);
CREATE TABLE IF NOT EXISTS costs (
 id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
 kind TEXT NOT NULL, amount REAL NOT NULL, created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id,id);
CREATE INDEX IF NOT EXISTS idx_timeline_conversation ON timeline(conversation_id,id);
CREATE INDEX IF NOT EXISTS idx_operations_status ON operations(status,created);
CREATE INDEX IF NOT EXISTS idx_conversations_status ON conversations(status,updated);
"""


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


class Store:
    def __init__(self, path):
        self.path = str(path)
        self.postgres = self.path.startswith(("postgres://", "postgresql://"))
        if not self.postgres:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            if self.postgres:
                schema = SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY").replace(" REAL", " DOUBLE PRECISION")
                for statement in schema.split(";"):
                    if statement.strip():
                        conn.execute(statement)
            else:
                conn.executescript(SCHEMA)

    @contextlib.contextmanager
    def connect(self):
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row
            conn = psycopg.connect(self.path, row_factory=dict_row, connect_timeout=10)
        else:
            conn = sqlite3.connect(self.path, timeout=15)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield PostgresConnection(conn) if self.postgres else conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def one(self, sql, args=()):
        with self.connect() as conn:
            row = conn.execute(sql, args).fetchone()
            return dict(row) if row else None

    def all(self, sql, args=()):
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def execute(self, sql, args=()):
        with self.connect() as conn:
            return conn.execute(sql, args).rowcount

    def event(self, cid, kind, detail=None):
        # Callers pass only controlled codes/metadata, never customer text or API responses.
        self.execute("INSERT INTO timeline(conversation_id,kind,detail,created) VALUES(?,?,?,?)",
                     (cid, kind, encode(detail or {}), time.time()))

    def message(self, cid, role, text):
        self.execute("INSERT INTO messages(conversation_id,role,text,created) VALUES(?,?,?,?)",
                     (cid, role, text, time.time()))

    def conversation(self, cid):
        row = self.one("SELECT * FROM conversations WHERE id=?", (cid,))
        if row:
            row["state"] = json.loads(row["state"])
        return row

    def save(self, c):
        self.execute("UPDATE conversations SET language=?,status=?,state=?,updated=?,resolved_at=? WHERE id=?",
                     (c["language"], c["status"], encode(c["state"]), time.time(), c.get("resolved_at"), c["id"]))

    def reserve_rate_slot(self, tenant, now, interval, defer=False):
        with self.connect() as db:
            if not self.postgres:
                db.execute("BEGIN IMMEDIATE")
            # Lock the existing tenant row before read-modify-write. The insert
            # also serializes simultaneous first reservations on PostgreSQL.
            db.execute("INSERT INTO rate_slots VALUES(?,?) ON CONFLICT(tenant) DO NOTHING", (tenant, 0))
            row = db.execute("SELECT next_at FROM rate_slots WHERE tenant=?" + (" FOR UPDATE" if self.postgres else ""), (tenant,)).fetchone()
            when = max(now, row["next_at"])
            next_at = max(row["next_at"], now + interval) if defer else when + interval
            db.execute("UPDATE rate_slots SET next_at=? WHERE tenant=?", (next_at, tenant))
            return when


class PostgresConnection:
    """Bind the repository's static parameterized queries with psycopg syntax.

    SQL templates are code-owned; customer data is always passed separately.
    This is intentionally not a general SQL translation layer.
    """
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, args=()):
        return self.connection.execute(sql.replace("?", "%s"), args)
