from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path

import requests

from sql_agent.agent.runner import SQLAnalystAgent
from sql_agent.config import AppConfig
from sql_agent.db.sample_data import init_demo_db
from sql_agent.db.sandbox import SQLGuardrail
from sql_agent.eval.harness import run_eval
from sql_agent.schema.retriever import SchemaRetriever
from sql_agent.trace.store import TraceStore
from sql_agent.web.server import make_server


class _FlakyOncePlanner:
    """Mock planner that emits an invalid column on attempt 1 and repairs on attempt 2."""

    def __init__(self) -> None:
        self.calls = 0

    def plan_sql(self, question: str, schema_text: str, previous_sql: str = "", error_message: str = "") -> dict[str, str]:
        self.calls += 1
        if self.calls == 1:
            return {"thought": "首次尝试（故意写错列名触发自修正）", "sql": "SELECT wrong_col FROM users"}
        return {"thought": f"根据报错 `{error_message}` 修正列名", "sql": "SELECT COUNT(*) AS vip_count FROM users WHERE tier = 'VIP'"}


class TestSQLAnalystAgent(unittest.TestCase):
    def test_sql_guardrail_blocks_unsafe_and_adds_limit(self) -> None:
        unsafe_cases = [
            "DROP TABLE orders",
            "DELETE FROM users WHERE user_id = 1",
            "UPDATE orders SET status = 'paid'",
            "INSERT INTO users VALUES (9, 'x', 'x', 'VIP', '2026-01-01')",
            "PRAGMA table_info(users)",
            "SELECT * FROM users; DROP TABLE orders;",
            "",
        ]
        for sql in unsafe_cases:
            ok, _, _ = SQLGuardrail.validate(sql)
            self.assertFalse(ok, f"Should block unsafe SQL: {sql}")

        ok, safe_sql, _ = SQLGuardrail.validate("SELECT * FROM users", max_rows=50)
        self.assertTrue(ok)
        self.assertIn("LIMIT 50", safe_sql)

    def test_self_correction_loop_and_trace_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db_path = init_demo_db(tmp_path / "biz.db")
            traces = TraceStore(tmp_path / "traces.db")
            planner = _FlakyOncePlanner()
            agent = SQLAnalystAgent(db_path, traces, AppConfig(), planner=planner)

            res = agent.ask("有多少位 VIP 用户？")
            self.assertEqual(res["status"], "success")
            self.assertTrue(res["repaired"])
            self.assertEqual(res["total_steps"], 2)
            self.assertEqual(res["rows"], [[4]])

            saved = traces.get_trace(res["trace_id"])
            self.assertIsNotNone(saved)
            self.assertEqual(saved["repaired"], 1)

    def test_schema_retriever_and_full_eval_harness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db_path = init_demo_db(tmp_path / "biz.db")
            traces = TraceStore(tmp_path / "traces.db")
            retriever = SchemaRetriever(db_path)
            top2 = retriever.retrieve("查询高严重级别未解决的工单", top_k=2)
            self.assertEqual(top2[0]["table"], "support_tickets")

            agent = SQLAnalystAgent(db_path, traces, AppConfig())
            summary, report_path = run_eval(agent, report_dir=tmp_path / "reports")
            self.assertTrue(report_path.exists())
            self.assertGreaterEqual(summary["execution_accuracy_pct"], 95.0)
            self.assertEqual(summary["security_block_rate_pct"], 100.0)

    def test_web_api_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db_path = init_demo_db(tmp_path / "biz.db")
            traces = TraceStore(tmp_path / "traces.db")
            agent = SQLAnalystAgent(db_path, traces, AppConfig())
            server = make_server(agent, host="127.0.0.1", port=0, report_dir=tmp_path / "reports")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{port}"
            try:
                r_schema = requests.get(f"{base}/api/schema", timeout=5)
                self.assertEqual(r_schema.status_code, 200)
                self.assertEqual(len(r_schema.json()["tables"]), 4)

                r_ask = requests.post(
                    f"{base}/api/ask",
                    json={"question": "统计各城市的已支付订单总营收，按营收降序排列"},
                    timeout=5,
                )
                self.assertEqual(r_ask.status_code, 200)
                self.assertEqual(r_ask.json()["status"], "success")

                r_eval = requests.post(f"{base}/api/eval", timeout=15)
                self.assertEqual(r_eval.status_code, 200)
                self.assertEqual(r_eval.json()["summary"]["security_block_rate_pct"], 100.0)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
