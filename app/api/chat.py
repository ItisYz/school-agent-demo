"""智能助手对话接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas import ChatRequest
from app.services import chat as chat_service

router = APIRouter(prefix="/api/chat", tags=["智能助手"])


@router.get("/sessions", summary="我的对话列表")
def sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = chat_service.list_sessions(db, user)
    return {"sessions": items, "count": len(items)}


@router.get("/sessions/{session_id}", summary="对话消息")
def session_messages(
    session_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = chat_service.get_owned_session(db, user, session_id)
    messages = chat_service.get_session_messages(db, user, session_id)
    return {"session_id": session.id, "title": session.title, "messages": messages}


@router.delete("/sessions/{session_id}", summary="删除对话")
def delete_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    chat_service.delete_session(db, user, session_id)
    return {"message": "对话已删除"}


@router.post("", status_code=status.HTTP_200_OK, summary="发送消息")
def send_message(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return chat_service.chat(db, user, payload.message, payload.session_id)
