"""LangChain Agent 中间件。

这些中间件不依赖业务代码，只做三件事：
1. 权限闸门：模型即使试图调用角色不允许的工具，也会被拦截；
2. 工具审计：记录每次工具调用的名称、参数、耗时和结果摘要；
3. 错误兜底：把工具异常转换成 ToolMessage，让模型能向用户解释。

注意：目前使用同步 invoke；如需异步调用，请为审计/错误中间件补上 awrap_tool_call。
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage

logger = logging.getLogger(__name__)

SENSITIVE_KEYS = ("password", "token", "secret", "api_key", "authorization")


def _sanitize(value: Any, depth: int = 0) -> Any:
    if depth > 2:
        return "…"
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            lowered = str(key).lower()
            if any(sensitive in lowered for sensitive in SENSITIVE_KEYS):
                result[key] = "***"
            else:
                result[key] = _sanitize(item, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_sanitize(item, depth + 1) for item in value[:8]]
    if isinstance(value, str):
        return value if len(value) <= 180 else value[:177] + "…"
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return str(value)[:180]


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)
    return str(content or "")


def _tool_message(text: str, request: Any, *, error: bool = True) -> ToolMessage:
    tool_call = getattr(request, "tool_call", {}) or {}
    return ToolMessage(
        content=text,
        tool_call_id=tool_call.get("id", ""),
        name=tool_call.get("name", ""),
        status="error" if error else "success",
    )


class ToolAccessMiddleware(AgentMiddleware):
    """角色权限闸门（纵深防御）。"""

    def __init__(self, role: str, allowed_tools: set[str]):
        self.role = role
        self.allowed_tools = set(allowed_tools)
        self.blocked: list[dict] = []

    @staticmethod
    def _tool_name(request: Any) -> str:
        return str((getattr(request, "tool_call", {}) or {}).get("name", ""))

    def wrap_tool_call(self, request, handler):
        name = self._tool_name(request)
        if name not in self.allowed_tools:
            logger.warning("角色 %s 试图调用未授权工具：%s", self.role, name)
            self.blocked.append({"tool": name, "reason": "角色未被允许调用该工具"})
            return _tool_message(
                json.dumps(
                    {"ok": False, "error": "当前身份没有权限调用该工具，请仅使用已授权的能力。"},
                    ensure_ascii=False,
                ),
                request,
            )
        return handler(request)


class ToolAuditMiddleware(AgentMiddleware):
    """记录工具调用轨迹与检索引用，供前端和聊天记录展示。"""

    def __init__(self):
        self.events: list[dict] = []
        self.citations: list[dict] = []

    def _record_result(self, request, result, elapsed_ms: int) -> None:
        tool_call = getattr(request, "tool_call", {}) or {}
        name = str(tool_call.get("name", ""))
        args = _sanitize(tool_call.get("args", {}) or {})
        content = _content_to_text(getattr(result, "content", ""))
        status = getattr(result, "status", "success")
        ok = status != "error"
        parsed: dict | None = None
        try:
            loaded = json.loads(content)
            if isinstance(loaded, dict):
                parsed = loaded
                if loaded.get("ok") is False:
                    ok = False
        except (json.JSONDecodeError, TypeError):
            parsed = None

        summary = ""
        if parsed:
            summary = str(parsed.get("message") or parsed.get("error") or "")
        if not summary:
            summary = content[:120] + ("…" if len(content) > 120 else "")
        self.events.append(
            {
                "type": "tool",
                "tool": name,
                "args": args,
                "ok": ok,
                "elapsed_ms": elapsed_ms,
                "summary": summary,
            }
        )
        if name == "search_school_knowledge" and parsed:
            for citation in parsed.get("citations") or []:
                if not isinstance(citation, dict):
                    continue
                key = (citation.get("title"), citation.get("source"))
                if key in {(c.get("title"), c.get("source")) for c in self.citations}:
                    continue
                self.citations.append(
                    {
                        "title": citation.get("title", ""),
                        "category": citation.get("category", ""),
                        "source": citation.get("source", ""),
                        "relevance": citation.get("relevance"),
                    }
                )

    def wrap_tool_call(self, request, handler):
        started = time.perf_counter()
        try:
            result = handler(request)
        except Exception as exc:  # 内层错误中间件通常已兜底；这里保留记录后继续抛出
            tool_call = getattr(request, "tool_call", {}) or {}
            self.events.append(
                {
                    "type": "tool",
                    "tool": str(tool_call.get("name", "")),
                    "args": _sanitize(tool_call.get("args", {}) or {}),
                    "ok": False,
                    "elapsed_ms": int((time.perf_counter() - started) * 1000),
                    "summary": f"{type(exc).__name__}: {exc}"[:160],
                }
            )
            raise
        self._record_result(request, result, int((time.perf_counter() - started) * 1000))
        return result


class ToolErrorMiddleware(AgentMiddleware):
    """把工具内部异常转成模型可读的 ToolMessage，避免 500 中断整轮对话。"""

    def wrap_tool_call(self, request, handler):
        try:
            return handler(request)
        except Exception as exc:
            tool_call = getattr(request, "tool_call", {}) or {}
            logger.exception("工具 %s 执行异常", tool_call.get("name"))
            return _tool_message(
                json.dumps(
                    {
                        "ok": False,
                        "error": f"工具执行失败（{type(exc).__name__}），请稍后重试或换一种问法。",
                    },
                    ensure_ascii=False,
                ),
                request,
            )
