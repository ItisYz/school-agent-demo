"""聊天会话持久化。"""
from __future__ import annotations

import json
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.service import AgentService
from app.agent.types import AgentResult
from app.config import get_settings
from app.errors import NotFoundError
from app.models import ChatMessage, ChatSession, User
from app.utils import dumps_json, iso, now_local

logger = logging.getLogger(__name__)


def _parse_meta(value: str | None) -> dict:
    try:
        data = json.loads(value or "{}")
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def serialize_message(message: ChatMessage) -> dict:
    return {
        "id": message.id,
        "session_id": message.session_id,
        "role": message.role,
        "content": message.content,
        "meta": _parse_meta(message.meta_json),
        "created_at": iso(message.created_at),
    }


def serialize_session(session: ChatSession, message_count: int) -> dict:
    return {
        "id": session.id,
        "title": session.title,
        "message_count": message_count,
        "created_at": iso(session.created_at),
        "updated_at": iso(session.updated_at),
    }


def list_sessions(db: Session, user: User) -> list[dict]:
    count_subquery = (
        select(func.count(ChatMessage.id))
        .where(ChatMessage.session_id == ChatSession.id)
        .correlate(ChatSession)
        .scalar_subquery()
    )
    rows = db.execute(
        select(ChatSession, count_subquery)
        .where(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())
    ).all()
    return [serialize_session(session, int(count or 0)) for session, count in rows]


def get_owned_session(db: Session, user: User, session_id: int) -> ChatSession:
    session = db.scalar(
        select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user.id)
    )
    if session is None:
        # 不区分“不存在”和“属于别人”，避免泄露会话是否存在
        raise NotFoundError("对话不存在")
    return session


def get_session_messages(db: Session, user: User, session_id: int) -> list[dict]:
    session = get_owned_session(db, user, session_id)
    messages = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.id)
    ).all()
    return [serialize_message(message) for message in messages]


def delete_session(db: Session, user: User, session_id: int) -> None:
    session = get_owned_session(db, user, session_id)
    db.delete(session)
    db.commit()


def _make_title(message: str) -> str:
    cleaned = " ".join((message or "").split())
    if not cleaned:
        return "新对话"
    return cleaned[:28] + ("…" if len(cleaned) > 28 else "")


def chat(db: Session, user: User, message: str, session_id: int | None = None) -> dict:
    """保存用户消息，运行 Agent，再保存助手回复。"""
    settings = get_settings()
    if session_id is not None:
        session = get_owned_session(db, user, session_id)
    else:
        session = ChatSession(user_id=user.id, title=_make_title(message))
        db.add(session)
        db.flush()

    # 历史消息在写入本轮问题之前读取，避免把当前问题喂两遍
    prior = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.id.desc())
        .limit(settings.chat_history_limit)
    ).all()
    history = [{"role": item.role, "content": item.content} for item in reversed(prior)]

    now = now_local()
    db.add(ChatMessage(session_id=session.id, role="user", content=message, meta_json="{}"))
    session.updated_at = now
    db.commit()
    db.refresh(session)

    try:
        result = AgentService(db, user).run(message, history)
    except Exception:  # AgentService 自身已做兜底；这里再防一层，保证对话可继续
        logger.exception("Agent 运行异常")
        result = AgentResult(
            reply="抱歉，系统处理这次请求时出现了问题。请稍后重试。",
            mode="fallback",
            warning="智能体内部异常，已记录日志。",
        )

    meta = {
        "mode": result.mode,
        "trace": result.trace,
        "citations": result.citations,
        "warning": result.warning,
        "latency_ms": result.latency_ms,
    }
    assistant = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=result.reply,
        meta_json=dumps_json(meta),
    )
    db.add(assistant)
    session.updated_at = now_local()
    db.commit()
    db.refresh(assistant)
    return {
        "session_id": session.id,
        "message": serialize_message(assistant),
        "mode": result.mode,
    }
