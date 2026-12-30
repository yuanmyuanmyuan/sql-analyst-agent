from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Any

FORBIDDEN_KEYWORDS = {
    "DROP",
    "DELETE",
    "UPDATE",
    "INSERT",
    "ALTER",
    "CREATE",
    "REPLACE",
    "TRUNCATE",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "VACUUM",
    "REINDEX",
}


class SQLGuardrail:
    """Strict read-only SQL validator with injection blocking and automatic LIMIT injection."""

    @staticmethod
    def validate(sql: str, max_rows: int = 100) -> tuple[bool, str, str]:
        """Return (is_safe, sanitized_sql, reason)."""
        if not sql or not sql.strip():
            return False, "", "SQL 为空"

        # Strip SQL comments
        cleaned = re.sub(r"--[^\n]*", " ", sql)
        cleaned = re.sub(r"/\*.*?\*/", " ", cleaned, flags=re.DOTALL).strip()
        cleaned = cleaned.rstrip(";").strip()

        if not cleaned:
            return False, "", "SQL 去除注释后为空"

        # Block stacked multi-statements
        if ";" in cleaned:
            return False, "", "安全拦截：禁止多语句分号拼接（防止 SQL 注入）"

        # Must start with SELECT or WITH
        first_token = cleaned.split(None, 1)[0].upper()
        if first_token not in ("SELECT", "WITH"):
            return False, "", f"安全拦截：仅允许只读 SELECT/WITH 查询，已拦截 `{first_token}`"

        # Block forbidden write/DDL/pragma keywords as standalone words
        upper_tokens = set(re.findall(r"\b[A-Z_]+\b", cleaned.upper()))
        hit = upper_tokens & FORBIDDEN_KEYWORDS
        if hit:
            return False, "", f"安全拦截：检测到禁止关键字 {sorted(hit)}"

        # Auto-append LIMIT if absent
        if not re.search(r"\bLIMIT\s+\d+", cleaned, re.IGNORECASE):
            cleaned = f"{cleaned} LIMIT {max_rows}"

        return True, cleaned, "OK"


class SQLSandboxExecutor:
    """Read-only SQLite sandbox executor."""

    def __init__(self, db_path: str | Path, max_rows: int = 100) -> None:
        self.db_path = Path(db_path).resolve()
        self.max_rows = max_rows

    def execute(self, sql: str) -> dict[str, Any]:
        ok, safe_sql, reason = SQLGuardrail.validate(sql, max_rows=self.max_rows)
        if not ok:
            return {
                "ok": False,
                "blocked": True,
                "error": reason,
                "sql": sql,
                "columns": [],
                "rows": [],
                "row_count": 0,
                "elapsed_ms": 0.0,
            }

        uri = f"file:{self.db_path.as_posix()}?mode=ro"
        t0 = time.perf_counter()
        conn = sqlite3.connect(uri, uri=True, timeout=3.0)
        try:
            cur = conn.execute(safe_sql)
            columns = [desc[0] for desc in (cur.description or [])]
            rows = [list(r) for r in cur.fetchall()]
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "ok": True,
                "blocked": False,
                "error": "",
                "sql": safe_sql,
                "columns": columns,
                "rows": rows,
                "row_count": len(rows),
                "elapsed_ms": elapsed_ms,
            }
        except sqlite3.Error as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "ok": False,
                "blocked": False,
                "error": str(exc),
                "sql": safe_sql,
                "columns": [],
                "rows": [],
                "row_count": 0,
                "elapsed_ms": elapsed_ms,
            }
        finally:
            conn.close()
