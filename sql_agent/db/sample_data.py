from __future__ import annotations

import sqlite3
from pathlib import Path


def init_demo_db(db_path: str | Path, overwrite: bool = False) -> Path:
    """Create a realistic relational SQLite business database for Text-to-SQL & Eval."""
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists() and not overwrite:
        return p
    if p.exists() and overwrite:
        p.unlink()

    conn = sqlite3.connect(str(p))
    try:
        with conn:
            conn.executescript(
                """
                CREATE TABLE users (
                    user_id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    city TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    signup_date TEXT NOT NULL
                );

                CREATE TABLE products (
                    product_id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    unit_price REAL NOT NULL
                );

                CREATE TABLE orders (
                    order_id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    qty INTEGER NOT NULL,
                    total_amount REAL NOT NULL,
                    status TEXT NOT NULL,
                    order_date TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id),
                    FOREIGN KEY (product_id) REFERENCES products(product_id)
                );

                CREATE TABLE support_tickets (
                    ticket_id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    category TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    resolved INTEGER NOT NULL,
                    created_date TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                );
                """
            )

            users = [
                (1, "张伟", "上海", "VIP", "2025-01-12"),
                (2, "李娜", "合肥", "VIP", "2025-03-08"),
                (3, "王强", "南京", "Standard", "2025-04-20"),
                (4, "陈敏", "北京", "VIP", "2025-06-15"),
                (5, "刘洋", "上海", "Standard", "2025-08-01"),
                (6, "赵雪", "合肥", "Standard", "2025-10-19"),
                (7, "孙磊", "南京", "VIP", "2026-01-05"),
                (8, "周婷", "北京", "Standard", "2026-02-14"),
            ]
            conn.executemany("INSERT INTO users VALUES (?, ?, ?, ?, ?)", users)

            products = [
                (101, "AI文档解析企业版", "AI软件", 2400.0),
                (102, "GPU算力云主机月卡", "云服务", 1800.0),
                (103, "数通自动化巡检套件", "运维工具", 3200.0),
                (104, "大模型评测平台订阅", "AI软件", 1500.0),
                (105, "企业知识库RAG部署包", "AI软件", 4000.0),
            ]
            conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", products)

            orders = [
                (1001, 1, 105, 1, 4000.0, "paid", "2026-01-10"),
                (1002, 2, 101, 2, 4800.0, "paid", "2026-01-18"),
                (1003, 3, 102, 1, 1800.0, "paid", "2026-02-02"),
                (1004, 4, 103, 1, 3200.0, "paid", "2026-02-15"),
                (1005, 1, 104, 2, 3000.0, "paid", "2026-03-05"),
                (1006, 5, 102, 1, 1800.0, "refunded", "2026-03-11"),
                (1007, 2, 105, 1, 4000.0, "paid", "2026-04-03"),
                (1008, 6, 101, 1, 2400.0, "paid", "2026-04-22"),
                (1009, 7, 103, 2, 6400.0, "paid", "2026-05-09"),
                (1010, 8, 104, 1, 1500.0, "refunded", "2026-05-19"),
                (1011, 4, 105, 1, 4000.0, "paid", "2026-06-01"),
                (1012, 1, 102, 3, 5400.0, "paid", "2026-06-20"),
            ]
            conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)", orders)

            tickets = [
                (201, 1, "权限配置", "high", 0, "2026-06-10"),
                (202, 2, "API限流", "medium", 1, "2026-06-12"),
                (203, 3, "网络超时", "high", 0, "2026-06-15"),
                (204, 4, "账单核对", "low", 1, "2026-06-18"),
                (205, 7, "模型部署", "high", 1, "2026-06-21"),
                (206, 5, "退款咨询", "medium", 0, "2026-06-25"),
            ]
            conn.executemany("INSERT INTO support_tickets VALUES (?, ?, ?, ?, ?, ?)", tickets)
    finally:
        conn.close()
    return p
