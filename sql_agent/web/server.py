from __future__ import annotations

import json
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from sql_agent.agent.runner import SQLAnalystAgent
from sql_agent.eval.harness import run_eval


def _make_handler(agent: SQLAnalystAgent, static_dir: Path, report_dir: Path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def _send_json(self, data: Any, status: int = 200) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, path: Path) -> None:
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/" or self.path == "/index.html":
                self._send_html(static_dir / "index.html")
                return
            if self.path == "/api/schema":
                self._send_json({"tables": agent.retriever.introspect()})
                return
            if self.path == "/api/traces":
                self._send_json({"traces": agent.trace_store.list_traces(limit=25)})
                return
            m = re.match(r"^/api/traces/([^/]+)$", self.path)
            if m:
                tr = agent.trace_store.get_trace(m.group(1))
                if not tr:
                    self._send_json({"error": "trace not found"}, status=404)
                    return
                self._send_json(tr)
                return
            self._send_json({"error": "not found"}, status=404)

        def do_POST(self) -> None:
            if self.path == "/api/ask":
                payload = self._read_json()
                question = str(payload.get("question") or "").strip()
                if not question:
                    self._send_json({"error": "请输入问题"}, status=400)
                    return
                res = agent.ask(question)
                self._send_json(res)
                return
            if self.path == "/api/eval":
                summary, rpath = run_eval(agent, report_dir=report_dir)
                self._send_json({"summary": summary, "report_path": str(rpath)})
                return
            self._send_json({"error": "not found"}, status=404)

    return Handler


def make_server(
    agent: SQLAnalystAgent,
    host: str = "127.0.0.1",
    port: int = 8766,
    report_dir: str | Path = "reports",
) -> ThreadingHTTPServer:
    static_dir = Path(__file__).resolve().parent / "static"
    return ThreadingHTTPServer((host, port), _make_handler(agent, static_dir, Path(report_dir)))


def run_server(
    agent: SQLAnalystAgent,
    host: str = "127.0.0.1",
    port: int = 8766,
    open_browser: bool = True,
    report_dir: str | Path = "reports",
) -> None:
    server = make_server(agent, host=host, port=port, report_dir=report_dir)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"SQL Analyst Agent 控制台已启动: {url}  (按 Ctrl+C 退出)")
    if open_browser:
        t = threading.Timer(0.5, lambda: webbrowser.open(url))
        t.daemon = True
        t.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止服务。")
    finally:
        server.server_close()
