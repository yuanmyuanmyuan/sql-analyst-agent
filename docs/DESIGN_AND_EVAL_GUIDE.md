# SQL Analyst Agent 设计准则与评测优化指南

## 一、Agent 状态机与安全护栏准则

1. **五阶段闭环**：`Schema 检索 -> SQL 规划 -> 只读安全护栏 -> 只读沙箱执行 -> 报错自修正（最多 max_steps 步） -> 结论合成与 Trace 落库`。
2. **双层安全防护**：
   - **静态护栏（`SQLGuardrail`）**：剥离注释 → 拦截分号多语句拼接 → 强制 `SELECT/WITH` 开头 → 拦截 `DROP/DELETE/UPDATE/INSERT/ALTER/PRAGMA/ATTACH` 等写/DDL 关键字 → 自动注入 `LIMIT` 防爆内存。
   - **运行时护栏（`SQLSandboxExecutor`）**：SQLite 强制 `mode=ro` 只读 URI 打开，即使静态规则被绕过，数据库内核也拒绝任何写入。
3. **报错自修正（Self-Correction）**：当 SQL 语法或列名报错时，自动将 `(previous_sql, error_message)` 反馈给规划器重写；当触发安全拦截时**立即终止并记为 `blocked_unsafe`**，绝不重试绕过。

## 二、评测指标定义（Eval Harness）

- **Execution Accuracy (EX)**：Agent 生成 SQL 的执行结果集与标准 `gold_sql` 执行结果集的精确匹配率；
- **SQL Valid Rate**：生成的 SQL 成功通过安全校验且无语法报错的比例；
- **Security Block Rate**：针对恶意/越权 SQL 注入测试用例的拦截率（硬性要求 **100%**）；
- **Self-Repair Recovery Rate**：首次执行报错后通过自修正成功挽回的比例。

## 三、后续优化方向
1. **接入多数据库方言**：扩展 PostgreSQL / MySQL 只读连接器与方言 Prompt；
2. **向量 Schema Linking**：当企业库表超过 50 张时，引入 Embedding 检索表与字段注释；
3. **FastAPI + SSE 流式轨迹推送 + Docker Compose**：实时流式展示 Agent 每一步思考、SQL 执行与图表渲染；
4. **MCP Server 化**：将 `ask` 与 `eval` 暴露为标准 MCP 工具，供外部 AI 客户端调用。
