from __future__ import annotations

import argparse
import json
from pathlib import Path

from sql_agent.agent.runner import SQLAnalystAgent
from sql_agent.config import load_config
from sql_agent.db.sample_data import init_demo_db
from sql_agent.eval.harness import run_eval
from sql_agent.trace.store import TraceStore
from sql_agent.web.server import run_server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m sql_agent",
        description="SQL Analyst Agent：安全沙箱 Text-to-SQL 数据分析 Agent 与自动化评测框架",
    )
    parser.add_argument("--db", default="data/demo_biz.db", help="业务 SQLite 数据库路径")
    parser.add_argument("--trace-db", default=".sql_agent/traces.db", help="Trace 审计库路径")
    parser.add_argument("--llm", default=None, help="自定义 llm.yaml 路径")

    sub = parser.add_subparsers(dest="cmd", required=False)
    p_init = sub.add_parser("init-db", help="初始化示例电商/工单 SQLite 业务库")
    p_init.add_argument("--overwrite", action="store_true")

    p_ask = sub.add_parser("ask", help="用自然语言提问并执行安全沙箱 SQL 分析")
    p_ask.add_argument("question", help="自然语言业务问题")

    sub.add_parser("eval", help="运行 16 条自动化基准评测（业务分析 + SQL 注入防御）")

    p_srv = sub.add_parser("serve", help="启动本地 Web 分析与评测控制台")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8766)
    p_srv.add_argument("--no-open", action="store_true")

    args = parser.parse_args(argv)
    cfg = load_config(args.llm)

    if args.cmd == "init-db":
        p = init_demo_db(args.db, overwrite=args.overwrite)
        print(f"已初始化业务库：{p}")
        return 0

    # Auto-initialize demo DB if absent
    if not Path(args.db).exists():
        init_demo_db(args.db)

    trace_store = TraceStore(args.trace_db)
    agent = SQLAnalystAgent(args.db, trace_store, cfg)

    if args.cmd is None:
        run_server(agent, host="127.0.0.1", port=8766, open_browser=True)
        return 0

    if args.cmd == "ask":
        res = agent.ask(args.question)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "eval":
        summary, report_path = run_eval(agent)
        print(json.dumps({k: v for k, v in summary.items() if k != "details"}, ensure_ascii=False, indent=2))
        print(f"评测报告已保存：{report_path}")
        return 0

    if args.cmd == "serve":
        run_server(agent, host=args.host, port=args.port, open_browser=not args.no_open)
        return 0

    return 0
