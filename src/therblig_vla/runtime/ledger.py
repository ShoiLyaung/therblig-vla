"""One durable ledger per provider and trusted caller scope. All mutations use explicit transactions."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

from ..protocol.canonical import jcs_bytes

_SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS admissions (
    invocation_id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, digest TEXT NOT NULL,
    invocation BLOB NOT NULL, execution_id TEXT UNIQUE NOT NULL, card BLOB, receipt BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS executions (
    execution_id TEXT PRIMARY KEY REFERENCES admissions(execution_id),
    snapshot BLOB NOT NULL, runnable INTEGER NOT NULL, reserved INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS cancels (
    request_key TEXT PRIMARY KEY, execution_id TEXT NOT NULL REFERENCES executions(execution_id),
    digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cancel_replies (
    request_key TEXT PRIMARY KEY REFERENCES cancels(request_key), body BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS runnable_executions ON executions(runnable);
CREATE INDEX IF NOT EXISTS pending_admissions ON admissions(invocation_id)
    WHERE json_extract(CAST(receipt AS TEXT), '$.status') = 'PENDING';
"""


class SqliteLedger:
    def __init__(self, db: sqlite3.Connection):
        self._db = db
        self.lock = RLock()
        self._unverified = set()

    @classmethod
    def open(cls, path: Path | str) -> "SqliteLedger":
        db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript(_SCHEMA)
            ledger = cls(db)
            with ledger.transaction():
                db.execute("UPDATE executions SET runnable=-1 WHERE runnable=1")
                ledger.reject_pending(db, limit=-1)
                # The single FIFO runner settles in execution order. Shared reads end only their own access.
                terminal = db.execute("SELECT snapshot FROM executions WHERE runnable=0 ORDER BY rowid")
                for (snapshot,) in terminal:
                    result = json.loads(snapshot)["result"]
                    for row in result["evidence"]["controller_summary"]["resources"]:
                        scope = result["body_ref"]["body_id"], row["resource_id"]
                        if row["disposition"] != "RELEASED":
                            ledger._unverified.add(scope)
                        elif any(g["access"] != "OBSERVE" for g in row["grants"]):
                            ledger._unverified.discard(scope)
        except BaseException:
            db.close()
            raise
        return ledger

    @staticmethod
    def reject_pending(db, limit=1):
        rows = db.execute(
            "SELECT receipt FROM admissions "
            "WHERE json_extract(CAST(receipt AS TEXT), '$.status') = 'PENDING' ORDER BY rowid LIMIT ?",
            (limit,),
        ).fetchall()
        for (raw,) in rows:
            receipt = json.loads(raw)
            receipt.update(status="REJECTED", reason_code="admission/interrupted")
            db.execute(
                "UPDATE admissions SET receipt=? WHERE invocation_id=?",
                (jcs_bytes(receipt), receipt["invocation_id"]),
            )
        return bool(rows)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self.lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.commit()
            except BaseException:
                self._db.rollback()
                raise

    def get(self, query, params=()):
        with self.lock:
            return self._db.execute(query, params).fetchone()

    def covered_from(self, now):
        with self.transaction() as db:
            db.execute("INSERT OR IGNORE INTO metadata VALUES ('covered_from',?)", (jcs_bytes(now),))
            return db.execute("SELECT value FROM metadata WHERE key='covered_from'").fetchone()[0]

    def isolated_scope(self, body_id, resources):
        with self.lock:
            if any(
                body_id in (None, body) and (not resources or rid in resources)
                for body, rid in self._unverified
            ):
                return True
            rows = self._db.execute(
                "SELECT invocation FROM admissions JOIN executions USING(execution_id) WHERE runnable=-1"
            )
            for row in rows:
                inv = json.loads(row[0])
                if body_id is not None and inv["body_ref"]["body_id"] != body_id:
                    continue
                if not resources or any(b["resource_id"] in resources for b in inv["bindings"]):
                    return True
            return False

    def close(self) -> None:
        with self.lock:
            self._db.close()
