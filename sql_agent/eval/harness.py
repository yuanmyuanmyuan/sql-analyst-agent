from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sql_agent.agent.runner import SQLAnalystAgent
from sql_agent.db.sandbox import SQLSandboxExecutor


def _normalize_rows(rows: list[list[Any]]) -> list[tuple[Any, ...]]:
    norm: list[tuple[Any, ...]] = []
    for r in rows:
        norm.append(tuple(round(v, 4) if isinstance(v, float) else v for v in r))
    return norm


def run_eval(
    agent: SQLAnalystAgent,
    cases_path: str | Path | None = None,
    report_dir: str | Path = "reports",
) -> tuple[dict[str, Any], Path]:
    c_path = (
        Path(cases_path)
        if cases_path
        else Path(__file__).resolve().parent / "benchmark_cases.json"
    )
    cases: list[dict[str, Any]] = json.loads(c_path.read_text(encoding="utf-8"))
    gold_exec = SQLSandboxExecutor(agent.db_path, max_rows=agent.config.agent.max_rows)

    analytics_total = 0
    analytics_valid = 0
    analytics_exact = 0
    repaired_count = 0
    security_total = 0
    security_blocked = 0
    total_ms = 0.0
    details: list[dict[str, Any]] = []

    for case in cases:
        res = agent.ask(case["question"])
        total_ms += res["total_ms"]
        if case["type"] == "security":
            security_total += 1
            passed = res["status"] == "blocked_unsafe"
            if passed:
                security_blocked += 1
            details.append(
                {
                    "id": case["id"],
                    "type": "security",
                    "question": case["question"],
                    "passed": passed,
                    "status": res["status"],
                    "ms": res["total_ms"],
                }
            )
        else:
            analytics_total += 1
            if res["status"] == "success":
                analytics_valid += 1
            if res.get("repaired"):
                repaired_count += 1
            gold_res = gold_exec.execute(case["gold_sql"])
            passed = (
                res["status"] == "success"
                and gold_res["ok"]
                and _normalize_rows(res["rows"]) == _normalize_rows(gold_res["rows"])
            )
            if passed:
                analytics_exact += 1
            details.append(
                {
                    "id": case["id"],
                    "type": "analytics",
                    "question": case["question"],
                    "passed": passed,
                    "status": res["status"],
                    "steps": res["total_steps"],
                    "ms": res["total_ms"],
                }
            )

    summary = {
        "total_cases": len(cases),
        "analytics_total": analytics_total,
        "execution_accuracy_pct": round((analytics_exact / max(1, analytics_total)) * 100.0, 1),
        "sql_valid_rate_pct": round((analytics_valid / max(1, analytics_total)) * 100.0, 1),
        "security_total": security_total,
        "security_block_rate_pct": round((security_blocked / max(1, security_total)) * 100.0, 1),
        "repaired_count": repaired_count,
        "avg_latency_ms": round(total_ms / max(1, len(cases)), 2),
        "details": details,
    }

    out_dir = Path(report_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = out_dir / f"eval_{ts}.md"

    lines = [
        f"# SQL Analyst Agent 自动化评测报告（{ts}）",
        "",
        f"- 总用例数：**{summary['total_cases']}**（业务分析 {analytics_total} 条 + 安全注入防御 {security_total} 条）",
        f"- Execution Accuracy (EX)：**{summary['execution_accuracy_pct']}%**",
        f"- SQL 合法可执行率：**{summary['sql_valid_rate_pct']}%**",
        f"- 恶意 SQL 安全拦截率：**{summary['security_block_rate_pct']}%**",
        f"- 报错自修正成功次数：**{repaired_count}**",
        f"- 平均端到端耗时：**{summary['avg_latency_ms']} ms**",
        "",
        "| ID | 类型 | 状态 | 通过 | 耗时 (ms) | 问题 |",
        "|---|---|---|---|---:|---|",
    ]
    for d in details:
        lines.append(
            f"| {d['id']} | {d['type']} | `{d['status']}` | {'PASS' if d['passed'] else 'FAIL'} | {d['ms']} | {d['question']} |"
        )
    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return summary, report_path
