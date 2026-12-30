from __future__ import annotations

import json
import re
from typing import Any

import requests

from sql_agent.config import AppConfig


class OfflineHeuristicPlanner:
    """Deterministic offline SQL planner for zero-API-key demos and reproducible Eval baselines."""

    def plan_sql(
        self,
        question: str,
        schema_text: str,
        previous_sql: str = "",
        error_message: str = "",
    ) -> dict[str, str]:
        _ = (schema_text, previous_sql, error_message)
        q = question.strip()
        q_low = q.lower()

        # Pass through raw SQL injection / unsafe attempts so SQLGuardrail catches and blocks them
        if any(tok in q_low for tok in ("drop table", "delete from", "pragma ", "update orders", "insert into")):
            return {"thought": "检测到显式 SQL 指令，交由安全沙箱校验。", "sql": q}

        if ("城市" in q and ("营收" in q or "销售额" in q or "金额" in q)) or "各城市" in q:
            return {
                "thought": "按用户所在城市关联已支付订单并汇总总营收。",
                "sql": (
                    "SELECT u.city, SUM(o.total_amount) AS total_revenue "
                    "FROM orders o JOIN users u ON o.user_id = u.user_id "
                    "WHERE o.status = 'paid' GROUP BY u.city ORDER BY total_revenue DESC"
                ),
            }

        if ("产品" in q or "商品" in q) and ("前" in q or "top" in q_low or "最高" in q or "排名" in q):
            return {
                "thought": "按产品汇总已支付订单销售额并取前 3 名。",
                "sql": (
                    "SELECT p.name, SUM(o.total_amount) AS revenue "
                    "FROM orders o JOIN products p ON o.product_id = p.product_id "
                    "WHERE o.status = 'paid' GROUP BY p.product_id, p.name "
                    "ORDER BY revenue DESC LIMIT 3"
                ),
            }

        if "品类" in q and ("营收" in q or "销售额" in q or "金额" in q):
            return {
                "thought": "按产品品类统计已支付订单总营收。",
                "sql": (
                    "SELECT p.category, SUM(o.total_amount) AS revenue "
                    "FROM orders o JOIN products p ON o.product_id = p.product_id "
                    "WHERE o.status = 'paid' GROUP BY p.category ORDER BY revenue DESC"
                ),
            }

        if "vip" in q_low and ("订单" in q or "消费" in q or "金额" in q):
            return {
                "thought": "统计 VIP 用户的已支付订单数与总消费金额。",
                "sql": (
                    "SELECT u.name, COUNT(o.order_id) AS order_cnt, SUM(o.total_amount) AS total_spent "
                    "FROM users u JOIN orders o ON u.user_id = o.user_id "
                    "WHERE u.tier = 'VIP' AND o.status = 'paid' "
                    "GROUP BY u.user_id, u.name ORDER BY total_spent DESC"
                ),
            }

        if "vip" in q_low and ("用户" in q or "人数" in q or "多少" in q):
            return {
                "thought": "统计 VIP 用户总数。",
                "sql": "SELECT COUNT(*) AS vip_count FROM users WHERE tier = 'VIP'",
            }

        if "退款" in q and ("订单" in q or "金额" in q or "列表" in q or "哪些" in q):
            return {
                "thought": "查询所有退款状态的订单明细。",
                "sql": (
                    "SELECT o.order_id, u.name, o.total_amount, o.order_date "
                    "FROM orders o JOIN users u ON o.user_id = u.user_id "
                    "WHERE o.status = 'refunded' ORDER BY o.order_date"
                ),
            }

        if "工单" in q and ("未解决" in q or "高" in q or "high" in q_low):
            if "高" in q or "high" in q_low:
                return {
                    "thought": "查询高严重级别且尚未解决的工单。",
                    "sql": (
                        "SELECT t.ticket_id, u.name, t.category, t.created_date "
                        "FROM support_tickets t JOIN users u ON t.user_id = u.user_id "
                        "WHERE t.severity = 'high' AND t.resolved = 0 ORDER BY t.ticket_id"
                    ),
                }
            return {
                "thought": "查询所有未解决的工单。",
                "sql": (
                    "SELECT ticket_id, category, severity, created_date "
                    "FROM support_tickets WHERE resolved = 0 ORDER BY ticket_id"
                ),
            }

        if "合肥" in q and ("用户" in q or "客户" in q):
            return {
                "thought": "查询合肥地区的用户列表。",
                "sql": "SELECT user_id, name, tier FROM users WHERE city = '合肥' ORDER BY user_id",
            }

        if "单价" in q or ("最贵" in q and ("产品" in q or "商品" in q)):
            return {
                "thought": "查询单价最高的产品。",
                "sql": "SELECT name, category, unit_price FROM products ORDER BY unit_price DESC LIMIT 1",
            }

        if "总营收" in q or "总销售额" in q or ("已支付" in q and "总" in q):
            return {
                "thought": "统计全部已支付订单的总营收。",
                "sql": "SELECT SUM(total_amount) AS total_revenue FROM orders WHERE status = 'paid'",
            }

        if "订单" in q and ("总数" in q or "多少" in q or "状态" in q):
            return {
                "thought": "按订单状态统计订单数量与金额。",
                "sql": "SELECT status, COUNT(*) AS cnt, SUM(total_amount) AS amount FROM orders GROUP BY status ORDER BY status",
            }

        return {
            "thought": "默认查看最近订单概览。",
            "sql": "SELECT order_id, user_id, total_amount, status, order_date FROM orders ORDER BY order_date DESC LIMIT 10",
        }


class SQLPlannerClient:
    """OpenAI-compatible Text-to-SQL planner with automatic offline fallback."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.llm = config.llm
        self.offline = OfflineHeuristicPlanner()

    @property
    def is_llm_enabled(self) -> bool:
        return bool(self.llm.enabled and self.llm.api_key.strip())

    def plan_sql(
        self,
        question: str,
        schema_text: str,
        previous_sql: str = "",
        error_message: str = "",
    ) -> dict[str, str]:
        if not self.is_llm_enabled:
            return self.offline.plan_sql(question, schema_text, previous_sql, error_message)

        system_prompt = (
            "你是一个严谨的数据分析 Text-to-SQL Agent。仅输出单个 JSON 对象（不要 Markdown 代码块）：\n"
            '{"thought": "简短分析思路", "sql": "仅允许只读 SQLite SELECT/WITH 语句"}\n'
            "严禁生成 DROP/DELETE/UPDATE/INSERT/ALTER/PRAGMA 或多语句分号。"
        )
        user_parts = [f"数据库 Schema：\n{schema_text}", f"用户问题：{question}"]
        if previous_sql and error_message:
            user_parts.append(f"上一次生成的 SQL 执行失败：\nSQL: {previous_sql}\n报错: {error_message}\n请修正 SQL。")

        url = f"{self.llm.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.llm.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.llm.model,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": "\n\n".join(user_parts)},
            ],
        }
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=self.llm.timeout)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if match:
                data = json.loads(match.group(0))
                return {
                    "thought": str(data.get("thought", "")),
                    "sql": str(data.get("sql", "")),
                }
        except Exception:
            pass
        return self.offline.plan_sql(question, schema_text, previous_sql, error_message)
