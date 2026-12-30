from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class AgentConfig:
    max_steps: int = 4
    max_rows: int = 100
    top_k_tables: int = 4


@dataclass
class LLMConfig:
    enabled: bool = False
    base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    api_key: str = ""
    model: str = "qwen-plus"
    timeout: int = 30


@dataclass
class AppConfig:
    agent: AgentConfig = field(default_factory=AgentConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)


def load_config(llm_path: str | Path | None = None) -> AppConfig:
    project_root = Path(__file__).resolve().parent.parent
    l_path = Path(llm_path) if llm_path else project_root / "config" / "llm.yaml"
    llm_cfg = LLMConfig()
    if l_path.exists():
        with l_path.open("r", encoding="utf-8") as f:
            raw: dict[str, Any] = yaml.safe_load(f) or {}
        llm_cfg = LLMConfig(
            enabled=bool(raw.get("enabled", False)),
            base_url=str(raw.get("base_url", llm_cfg.base_url)),
            api_key=str(raw.get("api_key", "")),
            model=str(raw.get("model", llm_cfg.model)),
            timeout=int(raw.get("timeout", llm_cfg.timeout)),
        )
    return AppConfig(agent=AgentConfig(), llm=llm_cfg)
