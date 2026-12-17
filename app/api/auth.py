"""认证接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user, get_optional_user
from app.models import User
from app.schemas import LoginRequest
from app.security import create_access_token, verify_password
from app.services import academic
from app.services.audit import log_audit

router = APIRouter(prefix="/api/auth", tags=["认证"])


def _profile_payload(user: User) -> dict:
    profile = user.student or user.teacher
    if user.student is not None:
        profile_data = academic.student_profile(user.student)
    elif user.teacher is not None:
        profile_data = academic.teacher_profile(user.teacher)
    else:
        profile_data = {"name": user.display_name, "role": user.role}
    return {"user": academic.public_user(user), "profile": profile_data}


@router.post("/login", summary="账号密码登录")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    settings = get_settings()
    user = db.scalar(select(User).where(User.username == payload.username.strip()))
    if user is None or not verify_password(payload.password, user.password_hash):
        if user is not None:
            log_audit(db, "auth.login_failed", {"reason": "bad_credentials"}, user=user, request=request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号或密码错误")
    if payload.role is not None and user.role != payload.role:
        log_audit(db, "auth.login_failed", {"reason": "role_mismatch"}, user=user, request=request)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号身份与所选入口不一致，请切换入口后重试")

    token = create_access_token(user.id, user.role)
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    log_audit(db, "auth.login", {"role": user.role}, user=user, request=request)
    return _profile_payload(user)


@router.post("/logout", summary="退出登录")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    settings = get_settings()
    response.delete_cookie(key=settings.cookie_name, path="/", samesite="lax", secure=settings.cookie_secure)
    if user is not None:
        log_audit(db, "auth.logout", {}, user=user, request=request)
    return {"message": "已退出登录"}


@router.get("/me", summary="当前登录用户")
def me(user: User = Depends(get_current_user)):
    return _profile_payload(user)
