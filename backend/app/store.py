from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from backend.app.config import settings
from backend.app.schemas import utc_now


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or settings.database_path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS objects (
                    kind TEXT NOT NULL,
                    id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (kind, id)
                );
                CREATE INDEX IF NOT EXISTS objects_by_kind ON objects(kind, updated_at);
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    at TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource_id TEXT,
                    detail TEXT NOT NULL
                );
                """
            )

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=15000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def put(self, kind: str, object_id: str, value: dict[str, Any]) -> None:
        payload = json.dumps(value, ensure_ascii=False)
        with self.connection() as conn:
            conn.execute(
                """INSERT INTO objects(kind, id, payload, updated_at) VALUES (?, ?, ?, ?)
                   ON CONFLICT(kind, id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at""",
                (kind, object_id, payload, utc_now()),
            )

    def get(self, kind: str, object_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT payload FROM objects WHERE kind=? AND id=?", (kind, object_id)
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def list(self, kind: str) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT payload FROM objects WHERE kind=? ORDER BY updated_at", (kind,)
            ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def delete(self, kind: str, object_id: str) -> bool:
        with self.connection() as conn:
            cursor = conn.execute("DELETE FROM objects WHERE kind=? AND id=?", (kind, object_id))
        return cursor.rowcount > 0

    def audit(self, actor: str, action: str, resource_id: str | None, detail: dict[str, Any]) -> None:
        with self.connection() as conn:
            conn.execute(
                "INSERT INTO audit_events(at, actor, action, resource_id, detail) VALUES (?, ?, ?, ?, ?)",
                (utc_now(), actor, action, resource_id, json.dumps(detail, ensure_ascii=False)),
            )

    def list_audit(self, limit: int = 200) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT id, at, actor, action, resource_id, detail FROM audit_events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "at": row["at"],
                "actor": row["actor"],
                "action": row["action"],
                "resource_id": row["resource_id"],
                "detail": json.loads(row["detail"]),
            }
            for row in rows
        ]


store = Store()
