from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

TABLE_SYNONYMS: dict[str, list[str]] = {
    "users": ["用户", "客户", "城市", "vip", "会员", "注册", "上海", "合肥", "南京", "北京", "user"],
    "products": ["产品", "商品", "品类", "单价", "价格", "ai软件", "云服务", "product"],
    "orders": ["订单", "销售", "营收", "金额", "退款", "已支付", "销量", "下单", "收入", "order"],
    "support_tickets": ["工单", "故障", "客服", "未解决", "严重", "高优", "ticket", "support"],
}


class SchemaRetriever:
    """Introspects SQLite schema + sample rows and selects top-K relevant tables for a question."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).resolve()

    def introspect(self) -> list[dict[str, Any]]:
        uri = f"file:{self.db_path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
            ]
            result: list[dict[str, Any]] = []
            for t in tables:
                cols = [
                    {"name": r[1], "type": r[2], "pk": bool(r[5])}
                    for r in conn.execute(f"PRAGMA table_info('{t}')").fetchall()
                ]
                samples = [list(r) for r in conn.execute(f"SELECT * FROM '{t}' LIMIT 2").fetchall()]
                result.append({"table": t, "columns": cols, "sample_rows": samples})
            return result
        finally:
            conn.close()

    def retrieve(self, question: str, top_k: int = 4) -> list[dict[str, Any]]:
        all_tables = self.introspect()
        if len(all_tables) <= top_k:
            return all_tables

        q_low = question.lower()
        scored: list[tuple[int, dict[str, Any]]] = []
        for tinfo in all_tables:
            tname = tinfo["table"]
            score = 0
            if tname.lower() in q_low:
                score += 3
            for kw in TABLE_SYNONYMS.get(tname, []):
                if kw in q_low:
                    score += 2
            for col in tinfo["columns"]:
                if col["name"].lower() in q_low:
                    score += 1
            scored.append((score, tinfo))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:top_k]]

    @staticmethod
    def format_for_prompt(schemas: list[dict[str, Any]]) -> str:
        lines: list[str] = []
        for s in schemas:
            col_str = ", ".join(f"{c['name']} {c['type']}" for c in s["columns"])
            lines.append(f"TABLE {s['table']} ({col_str})")
            if s["sample_rows"]:
                lines.append(f"  samples: {s['sample_rows']}")
        return "\n".join(lines)
