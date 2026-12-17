"""测试环境：在导入应用之前切换到临时 SQLite / Chroma 目录，并关闭真实大模型调用。"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="school-agent-test-"))

os.environ.update(
    {
        "APP_ENV": "test",
        "DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
        "CHROMA_DIR": str(_TMP / "chroma"),
        "UPLOAD_DIR": str(_TMP / "uploads"),
        "SECRET_KEY": "test-only-secret-key",
        "OPENAI_API_KEY": "",
        "EMBEDDING_PROVIDER": "local",
    }
)

# 必须在环境变量设置之后再导入应用
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def initialized_app():
    """启动一次 lifespan：建表、写种子数据、构建 Chroma 索引。"""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def client(initialized_app):
    """复用已启动的 TestClient，但每个测试前后清空 Cookie，避免登录态互相影响。"""
    initialized_app.cookies.clear()
    yield initialized_app
    initialized_app.cookies.clear()


@pytest.fixture()
def login():
    def _login(client: TestClient, username: str, role: str) -> dict:
        response = client.post(
            "/api/auth/login",
            json={"username": username, "password": "demo123", "role": role},
        )
        assert response.status_code == 200, response.text
        return response.json()

    return _login
