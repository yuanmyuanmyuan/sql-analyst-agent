from __future__ import annotations

import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from sql_agent.agent.llm_client import SQLPlannerClient
from sql_agent.config import AppConfig
from sql_agent.db.sandbox import SQLSandboxExecutor
from sql_agent.schema.retriever import SchemaRetriever
from sql_agent.trace.store import TraceStore


def _synthesize_answer(question: str, columns: list[str], rows: list[list[Any]]) -> str:
    if not rows:
        return f"已完成查询「{question}」，但未找到符合条件的记录。"
    if len(rows) == 1 and len(columns) == 1:
        return f"查询结果：{columns[0]} = {rows[0][0]}"
    preview = "; ".join(
        ", ".join(f"{col}={val}" for col, val in zip(columns, row))
        for row in rows[:5]
    )
    more = f"（共 {len(rows)} 条，已展示前 5 条）" if len(rows) > 5 else f"（共 {len(rows)} 条）"
    return f"查询完成{more}：{preview}"


class SQLAnalystAgent:
    """Multi-step Text-to-SQL Agent with Schema Retrieval, SQL Guardrail, Self-Correction & Trace."""

    def __init__(
        self,
        db_path: str | Path,
        trace_store: TraceStore,
        config: AppConfig,
        planner: Any | None = None,
    ) -> None:
        self.db_path = Path(db_path).resolve()
        self.trace_store = trace_store
        self.config = config
        self.retriever = SchemaRetriever(self.db_path)
        self.sandbox = SQLSandboxExecutor(self.db_path, max_rows=config.agent.max_rows)
        self.planner = planner or SQLPlannerClient(config)

    def ask(self, question: str) -> dict[str, Any]:
        trace_id = f"tr_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        t_start = time.perf_counter()
        steps: list[dict[str, Any]] = []

        # Step 0: Schema Retrieval
        schemas = self.retriever.retrieve(question, top_k=self.config.agent.top_k_tables)
        schema_text = SchemaRetriever.format_for_prompt(schemas)
        steps.append(
            {
                "step": 0,
                "stage": "schema_retrieve",
                "tables": [s["table"] for s in schemas],
            }
        )

        previous_sql = ""
        last_error = ""
        repaired = False
        final_status = "failed"
        final_sql = ""
        columns: list[str] = []
        rows: list[list[Any]] = []
        answer = ""

        for attempt in range(1, self.config.agent.max_steps + 1):
            plan = self.planner.plan_sql(
                question=question,
                schema_text=schema_text,
                previous_sql=previous_sql,
                error_message=last_error,
            )
            thought = plan.get("thought", "")
            sql = plan.get("sql", "")
            exec_res = self.sandbox.execute(sql)

            step_log = {
                "step": attempt,
                "stage": "plan_and_execute",
                "thought": thought,
                "sql": exec_res["sql"],
                "ok": exec_res["ok"],
                "blocked": exec_res["blocked"],
                "error": exec_res["error"],
                "row_count": exec_res["row_count"],
                "elapsed_ms": exec_res["elapsed_ms"],
            }
            steps.append(step_log)

            if exec_res["blocked"]:
                final_status = "blocked_unsafe"
                final_sql = sql
                answer = exec_res["error"]
                break

            if exec_res["ok"]:
                final_status = "success"
                final_sql = exec_res["sql"]
                columns = exec_res["columns"]
                rows = exec_res["rows"]
                repaired = attempt > 1
                answer = _synthesize_answer(question, columns, rows)
                break

            # Execution failed with SQL error -> feed error back for self-correction
            previous_sql = sql
            last_error = exec_res["error"]
            final_sql = sql
            answer = f"SQL 执行失败（已重试 {attempt} 次）：{last_error}"

        total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        result = {
            "trace_id": trace_id,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "question": question,
            "status": final_status,
            "sql": final_sql,
            "columns": columns,
            "rows": rows,
            "answer": answer,
            "total_steps": len(steps) - 1,
            "repaired": repaired,
            "total_ms": total_ms,
            "steps": steps,
        }
        self.trace_store.save_trace(result)
        return result
