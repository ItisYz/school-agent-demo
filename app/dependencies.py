"""FastAPI 依赖：当前用户、角色校验。"""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User
from app.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized(message: str = "尚未登录或登录状态已过期，请重新登录") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _extract_token(request: Request, credentials: HTTPAuthorizationCredentials | None) -> str | None:
    token = request.cookies.get(get_settings().cookie_name)
    if token:
        return token
    if credentials and credentials.credentials:
        return credentials.credentials
    return None


def resolve_user(
    request: Request,
    db: Session,
    credentials: HTTPAuthorizationCredentials | None,
) -> User | None:
    token = _extract_token(request, credentials)
    if not token:
        return None
    try:
        payload = decode_access_token(token)
    except Exception:
        return None
    user = db.get(User, int(payload["sub"]))
    return user


def get_optional_user(
    request: Request,
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> User | None:
    return resolve_user(request, db, credentials)


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> User:
    user = resolve_user(request, db, credentials)
    if user is None:
        raise _unauthorized()
    return user


def get_current_student(user: User = Depends(get_current_user)) -> User:
    if user.role != "student" or user.student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="该操作仅限学生账号")
    return user


def get_current_teacher(user: User = Depends(get_current_user)) -> User:
    if user.role != "teacher" or user.teacher is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="该操作仅限教师账号")
    return user
