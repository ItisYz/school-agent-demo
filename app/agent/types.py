"""智能体返回结构。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AgentResult:
    reply: str
    mode: str = "fallback"  # llm | fallback
    trace: list[dict] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    warning: str | None = None
    latency_ms: int = 0
