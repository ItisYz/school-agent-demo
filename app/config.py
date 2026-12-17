"""应用配置。

所有可变项都可以通过环境变量或项目根目录下的 .env 文件覆盖。
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _default_database_url() -> str:
    return f"sqlite:///{(PROJECT_ROOT / 'data' / 'school_agent.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---------- 基础信息 ----------
    app_name: str = "知校 · 校园资料管理 Agent"
    app_env: str = "demo"
    timezone: str = "Asia/Shanghai"
    debug: bool = False
    secret_key: str = "dev-only-change-me-9f8c1b7d5e6a4f2c"
    access_token_expire_minutes: int = 60 * 8
    cookie_name: str = "campus_agent_token"
    cookie_secure: bool = False

    # ---------- 存储 ----------
    database_url: str = _default_database_url()
    chroma_dir: str = str(PROJECT_ROOT / "data" / "chroma")
    knowledge_dir: str = str(PROJECT_ROOT / "data" / "knowledge")
    upload_dir: str = str(PROJECT_ROOT / "data" / "uploads")

    # ---------- 大模型（OpenAI 兼容接口，默认适配 DeepSeek） ----------
    openai_api_key: str = ""
    openai_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-chat"
    llm_temperature: float = 0.2
    llm_timeout_seconds: int = 45
    llm_max_retries: int = 1
    chat_history_limit: int = 12

    # ---------- RAG / Chroma ----------
    embedding_provider: str = "local"  # local | openai
    embedding_model: str = "text-embedding-3-small"
    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_dim: int = 384
    rag_top_k: int = 4
    rag_min_score: float = 0.08
    chroma_collection: str = "campus_knowledge"

    # ---------- 上传限制 ----------
    max_upload_mb: int = 8

    # ---------- 可选：跨域时填写（同源部署留空） ----------
    cors_origins: str = ""

    @property
    def llm_enabled(self) -> bool:
        key = (self.openai_api_key or "").strip()
        if not key:
            return False
        lowered = key.lower()
        placeholders = ("your-api-key", "your_api_key", "sk-xxx", "changeme", "replace-me")
        return not any(item in lowered for item in placeholders)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
