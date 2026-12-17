"""健康检查与系统信息。"""
from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings
from app.services.knowledge import get_knowledge_base, knowledge_error
from app.utils import iso, now_local

router = APIRouter(prefix="/api", tags=["系统"])

VERSION = "1.0.0"


@router.get("/health", summary="健康检查")
def health():
    settings = get_settings()
    kb = get_knowledge_base()
    chunks = None
    if kb is not None:
        try:
            chunks = kb.count()
        except Exception:
            chunks = None
    return {
        "status": "ok",
        "version": VERSION,
        "llm_enabled": settings.llm_enabled,
        "mode": "llm" if settings.llm_enabled else "fallback",
        "llm_model": settings.llm_model if settings.llm_enabled else None,
        "rag_ready": kb is not None,
        "knowledge_chunks": chunks,
        "knowledge_error": None if kb is not None else knowledge_error(),
        "embedding_provider": settings.embedding_provider,
        "server_time": iso(now_local()),
    }
