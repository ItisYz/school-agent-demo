"""简单的审计日志写入。"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.utils import dumps_json

logger = logging.getLogger(__name__)


def log_audit(
    db: Session,
    action: str,
    detail: object = "",
    *,
    user: User | None = None,
    request=None,
) -> None:
    try:
        request_id = getattr(request.state, "request_id", None) if request is not None else None
        ip_address = request.client.host if request is not None and request.client else None
        db.add(
            AuditLog(
                request_id=request_id,
                user_id=user.id if user is not None else None,
                action=action,
                detail=detail if isinstance(detail, str) else dumps_json(detail),
                ip_address=ip_address,
            )
        )
        db.commit()
    except Exception:  # 审计失败不应影响主流程
        db.rollback()
        logger.exception("写入审计日志失败：%s", action)
