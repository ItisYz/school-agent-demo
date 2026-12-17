"""FastAPI 应用入口。"""
from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import auth, chat, knowledge, student, system, teacher
from app.config import PROJECT_ROOT, get_settings
from app.database import SessionLocal, get_db, init_db
from app.dependencies import get_optional_user
from app.errors import AppError
from app.models import User
from app.seed import seed_database
from app.services import academic
from app.services.knowledge import init_knowledge_base, knowledge_error
from app.utils import current_semester_name

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("app.main")

settings = get_settings()
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
STATIC_DIR = Path(__file__).resolve().parent / "static"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # 本地目录（数据库、Chroma、上传）按需创建
    for directory in (PROJECT_ROOT / "data", Path(settings.chroma_dir), Path(settings.upload_dir)):
        try:
            Path(directory).mkdir(parents=True, exist_ok=True)
        except OSError:
            logger.exception("无法创建目录：%s", directory)

    init_db()
    with SessionLocal() as db:
        created = seed_database(db)
        if created:
            logger.info("已写入演示数据：学生可用 20230101 / demo123 登录")
        try:
            init_knowledge_base(db)
        except Exception:
            # 知识库失败不阻塞其他模块；健康检查、知识库页面会给出提示
            logger.exception("RAG 知识库初始化失败，系统将以“无 RAG”状态启动：%s", knowledge_error())
    yield


app = FastAPI(
    title=settings.app_name,
    version=system.VERSION,
    description="学生 / 教师校园资料管理 Agent Demo（FastAPI + LangChain + Chroma + RAG）",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

_cors_origins = [origin.strip() for origin in (settings.cors_origins or "").split(",") if origin.strip()]
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


# ---------------------------------------------------------------------------
# HTTP 中间件：请求 ID、访问日志、安全响应头
# ---------------------------------------------------------------------------
@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
    request.state.request_id = request_id
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time"] = f"{elapsed_ms:.1f}ms"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    # Swagger UI（/api/docs）需要从 jsdelivr 加载脚本和样式；其余资源全部同源
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "img-src 'self' data: https://fastapi.tiangolo.com; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "font-src 'self' data:; connect-src 'self'; base-uri 'self'; "
        "form-action 'self'; frame-ancestors 'none'"
    )
    if request.url.path.startswith("/api/") and request.url.path != "/api/health":
        logger.info(
            "%s %s -> %s %.0fms rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
            request_id,
        )
    return response


# ---------------------------------------------------------------------------
# 统一错误响应
# ---------------------------------------------------------------------------
@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code, "request_id": getattr(request.state, "request_id", None)},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    first = errors[0] if errors else {}
    location = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
    message = f"请求参数不合法：{location or '请求体'} {str(first.get('msg', '格式不正确')).removeprefix('Value error, ')}"
    return JSONResponse(
        status_code=422,
        content={
            "detail": message,
            "code": "invalid_request",
            "errors": [
                {
                    "loc": ".".join(str(part) for part in item.get("loc", ())),
                    "msg": str(item.get("msg", "")),
                    "type": item.get("type", ""),
                }
                for item in errors
            ],
            "request_id": getattr(request.state, "request_id", None),
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    detail = exc.detail if isinstance(exc.detail, str) else "请求失败"
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": detail, "code": f"http_{exc.status_code}", "request_id": getattr(request.state, "request_id", None)},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("未处理异常 rid=%s", getattr(request.state, "request_id", None))
    return JSONResponse(
        status_code=500,
        content={
            "detail": "服务器内部错误，请稍后重试",
            "code": "internal_error",
            "request_id": getattr(request.state, "request_id", None),
        },
    )


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------
app.include_router(auth.router)
app.include_router(student.router)
app.include_router(teacher.router)
app.include_router(knowledge.router)
app.include_router(chat.router)
app.include_router(system.router)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _profile_of(user: User) -> dict:
    if user.role == "student" and user.student is not None:
        return academic.student_profile(user.student)
    if user.role == "teacher" and user.teacher is not None:
        return academic.teacher_profile(user.teacher)
    return {"name": user.display_name, "role": user.role}


def _bootstrap(user: User) -> dict:
    return {
        "user": academic.public_user(user),
        "profile": _profile_of(user),
        "semester": current_semester_name(),
        "appName": settings.app_name,
        "version": system.VERSION,
    }


def _bootstrap_json(payload: dict) -> str:
    # 防止用户输入中出现 </script> 提前闭合脚本标签
    return (
        json.dumps(payload, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


@app.get("/", include_in_schema=False)
def index(user: User | None = Depends(get_optional_user)):
    return RedirectResponse(url="/app" if user else "/login", status_code=302)


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(request: Request, user: User | None = Depends(get_optional_user)):
    if user is not None:
        return RedirectResponse(url="/app", status_code=302)
    return templates.TemplateResponse(request=request, name="login.html", context={"app_name": settings.app_name})


@app.get("/app", response_class=HTMLResponse, include_in_schema=False)
def app_page(request: Request, user: User | None = Depends(get_optional_user)):
    if user is None:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "app_name": settings.app_name,
            "bootstrap_json": _bootstrap_json(_bootstrap(user)),
        },
    )


@app.get("/student", include_in_schema=False)
def student_redirect(user: User | None = Depends(get_optional_user)):
    return RedirectResponse(url="/app" if user else "/login", status_code=302)


@app.get("/teacher", include_in_schema=False)
def teacher_redirect(user: User | None = Depends(get_optional_user)):
    return RedirectResponse(url="/app" if user else "/login", status_code=302)
