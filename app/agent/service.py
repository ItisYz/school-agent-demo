"""LangChain Agent 运行入口：主路径调用大模型，失败时降级到本地规则引擎。"""
from __future__ import annotations

import logging
import time

from sqlalchemy.orm import Session

from app.agent.context import build_context
from app.agent.middleware import ToolAccessMiddleware, ToolAuditMiddleware, ToolErrorMiddleware
from app.agent.prompt import build_system_prompt
from app.agent.router import FallbackRouter
from app.agent.tools import build_tools
from app.agent.types import AgentResult
from app.config import get_settings
from app.models import User

logger = logging.getLogger(__name__)

SIDE_EFFECT_TOOLS = {"publish_assignment", "publish_exam"}


def _text_from_content(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(str(block.get("text", "")))
                elif "text" in block and block.get("type") not in {"tool_use", "tool_result"}:
                    parts.append(str(block.get("text", "")))
        return "\n".join(part for part in parts if part)
    return str(content or "")


class AgentService:
    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user
        self.context = build_context(user)
        self.settings = get_settings()
        self._pending_audit: ToolAuditMiddleware | None = None

    def run(self, message: str, history: list[dict] | None = None) -> AgentResult:
        if self.settings.llm_enabled:
            try:
                return self._run_llm(message, history or [])
            except Exception:
                logger.exception("大模型调用失败，准备降级")
                audit = self._pending_audit
                self._pending_audit = None
                # 如果发布类工具已经执行成功，绝不能再让本地规则引擎重复发布一次
                side_effect = bool(
                    audit
                    and any(
                        event.get("tool") in SIDE_EFFECT_TOOLS and event.get("ok")
                        for event in audit.events
                    )
                )
                if side_effect:
                    return AgentResult(
                        reply=(
                            "大模型在返回结果时出现了通信异常。刚才的发布操作可能已经执行成功，"
                            "请先到工作台核对，避免重复发布；如果没有生效，再重新提交一次。"
                        ),
                        mode="llm",
                        trace=audit.events if audit else [],
                        citations=audit.citations if audit else [],
                        warning="大模型响应中断；请以工作台数据为准。",
                        latency_ms=0,
                    )
                fallback_result = self._run_fallback(message)
                fallback_result.warning = "大模型调用失败，本次回答由本地规则引擎生成。"
                return fallback_result
        return self._run_fallback(message)

    # ------------------------------------------------------------------
    def _run_fallback(self, message: str) -> AgentResult:
        try:
            return FallbackRouter(self.db, self.context).answer(message)
        except Exception:
            logger.exception("本地规则引擎执行失败")
            return AgentResult(
                reply="抱歉，系统处理这次请求时出现了问题。请稍后重试，或换一种更明确的问法。",
                mode="fallback",
                warning="本地规则引擎出现内部异常，已记录日志。",
                latency_ms=0,
            )

    def _run_llm(self, message: str, history: list[dict]) -> AgentResult:
        from langchain.agents import create_agent
        from langchain_core.messages import AIMessage, HumanMessage
        from langchain_openai import ChatOpenAI

        tools = build_tools(self.db, self.context)
        allowed = {tool.name for tool in tools}
        guard = ToolAccessMiddleware(self.context.role, allowed)
        audit = ToolAuditMiddleware()
        error_middleware = ToolErrorMiddleware()
        self._pending_audit = audit

        llm = ChatOpenAI(
            model=self.settings.llm_model,
            api_key=self.settings.openai_api_key,
            base_url=self.settings.openai_base_url or None,
            temperature=self.settings.llm_temperature,
            timeout=self.settings.llm_timeout_seconds,
            max_retries=self.settings.llm_max_retries,
        )
        agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=build_system_prompt(self.context),
            middleware=[guard, audit, error_middleware],
        )

        messages = []
        for item in history[-self.settings.chat_history_limit :]:
            role = item.get("role")
            content = str(item.get("content") or "").strip()
            if not content:
                continue
            if role == "user":
                messages.append(HumanMessage(content=content))
            elif role == "assistant":
                messages.append(AIMessage(content=content))
        messages.append(HumanMessage(content=message))

        started = time.perf_counter()
        result = agent.invoke({"messages": messages}, config={"recursion_limit": 16})
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        reply = ""
        for item in reversed(result.get("messages", [])):
            if isinstance(item, AIMessage):
                text = _text_from_content(item.content).strip()
                if text:
                    reply = text
                    break
        if not reply:
            raise RuntimeError("大模型没有返回可展示的最终文本")

        trace = list(audit.events)
        for blocked in guard.blocked:
            trace.append(
                {
                    "type": "tool",
                    "tool": blocked.get("tool", ""),
                    "args": {},
                    "ok": False,
                    "elapsed_ms": 0,
                    "summary": blocked.get("reason", "未授权调用"),
                }
            )
        self._pending_audit = None
        return AgentResult(
            reply=reply,
            mode="llm",
            trace=trace,
            citations=audit.citations,
            latency_ms=elapsed_ms,
        )
