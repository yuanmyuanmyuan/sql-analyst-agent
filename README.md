# SQL Analyst Agent：安全沙箱 Text-to-SQL 数据分析 Agent 与自动化评测框架

面向 **AI Agent 工程 + 数据分析 + 自动化评测（Eval）** 的轻量级实战项目，开箱即用（零额外重依赖）：

- **多步 Agent 状态机**：Schema 自动检索 → SQL 生成 → 严格只读安全护栏 → SQLite 只读沙箱执行 → 报错自动重写自修正（Self-Correction） → 完整执行轨迹（Trace）落库。
- **双层 SQL 安全护栏**：静态拦截 `DROP / DELETE / UPDATE / INSERT / PRAGMA` 与分号多语句注入，自动补齐 `LIMIT`，配合 SQLite `mode=ro` 只读连接。
- **内置自动化评测套件（Eval Harness）**：自带 12 条多表关联/聚合分析题 + 4 条 SQL 注入防御题，一键计算 **Execution Accuracy (EX)**、**SQL 合法率**与 **100% 安全拦截率** 并输出 Markdown 报告。
- **一键本地 Web 控制台**：双击 `start_ui.bat` 或运行 `python -m sql_agent` 自动打开浏览器体验问答、结果表格、Agent 轨迹与一键评测。

---

## 快速体验

```powershell
cd F:\workout\sql-analyst-agent

# 方式一：一键打开本地 Web 控制台（http://127.0.0.1:8766）
python -m sql_agent

# 方式二：命令行直接提问或跑全套自动化评测
python -m sql_agent ask "统计各城市的已支付订单总营收，按营收降序排列"
python -m sql_agent eval

# 运行单元测试
python -m unittest discover -s tests -v
```

> 默认内置离线启发式规划器，零 API Key 即可跑通全流程与评测；复制 `config/llm.example.yaml` 为 `config/llm.yaml` 并填入 OpenAI 兼容 API Key 即可切换为真实大模型驱动。

详见设计文档：[docs/DESIGN_AND_EVAL_GUIDE.md](file:///F:/workout/sql-analyst-agent/docs/DESIGN_AND_EVAL_GUIDE.md)。
