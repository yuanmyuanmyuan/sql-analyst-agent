from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


class TraceStore:
    """SQLite execution trace store for Agent observability & debugging."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS traces (
                    trace_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    question TEXT NOT NULL,
                    status TEXT NOT NULL,
                    final_sql TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    total_steps INTEGER NOT NULL,
                    repaired INTEGER NOT NULL,
                    total_ms REAL NOT NULL,
                    steps_json TEXT NOT NULL
                )
                """
            )

    def save_trace(self, record: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO traces (
                    trace_id, created_at, question, status, final_sql,
                    answer, total_steps, repaired, total_ms, steps_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["trace_id"],
                    record["created_at"],
                    record["question"],
                    record["status"],
                    record["sql"],
                    record["answer"],
                    int(record["total_steps"]),
                    1 if record.get("repaired") else 0,
                    float(record["total_ms"]),
                    json.dumps(record["steps"], ensure_ascii=False),
                ),
            )

    def list_traces(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT trace_id, created_at, question, status, final_sql, total_steps, repaired, total_ms "
                "FROM traces ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM traces WHERE trace_id = ?", (trace_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["steps"] = json.loads(d.pop("steps_json"))
        return d
