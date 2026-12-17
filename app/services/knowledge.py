"""知识库业务：文档入库、列表、删除、检索与文件解析。"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.errors import AppError, ConflictError, InvalidInputError, NotFoundError
from app.models import KnowledgeDocument, User
from app.rag.knowledge_base import KnowledgeBase
from app.utils import iso

logger = logging.getLogger(__name__)

KNOWLEDGE_CATEGORIES = [
    "学籍考试",
    "选课重修",
    "教务教学",
    "图书资源",
    "奖助勤贷",
    "校园生活",
    "就业升学",
    "其他",
]

SUPPORTED_UPLOAD_EXTENSIONS = {".md", ".markdown", ".txt", ".pdf", ".docx"}

_kb: KnowledgeBase | None = None
_kb_error: str | None = None


def get_knowledge_base() -> KnowledgeBase | None:
    return _kb


def knowledge_error() -> str | None:
    return _kb_error


def init_knowledge_base(db: Session) -> KnowledgeBase:
    """在应用启动时初始化 Chroma 并导入 data/knowledge 下的内置资料。"""
    global _kb, _kb_error
    settings = get_settings()
    Path(settings.chroma_dir).mkdir(parents=True, exist_ok=True)
    try:
        kb = KnowledgeBase(settings)
        _kb = kb
        _kb_error = None
        seed_from_directory(db, kb)
        ensure_vector_index(db, kb)
        logger.info("知识库已就绪，Chroma 向量数：%s", kb.count())
        return kb
    except Exception as exc:  # 让其他功能仍可启动，健康检查和页面会提示知识库不可用
        _kb = None
        _kb_error = f"{type(exc).__name__}: {exc}"
        logger.exception("知识库初始化失败")
        raise


# ---------------------------------------------------------------------------
# 文件解析
# ---------------------------------------------------------------------------
def parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    """解析非常简单的 --- key: value --- 兆头。不依赖 PyYAML。"""
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not raw.startswith("---"):
        return {}, raw
    lines = raw.split("\n")
    end_index = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end_index = index
            break
    if end_index is None:
        return {}, raw
    metadata: dict[str, str] = {}
    for line in lines[1:end_index]:
        if ":" in line:
            key, value = line.split(":", 1)
            metadata[key.strip()] = value.strip().strip("\"'")
    return metadata, "\n".join(lines[end_index + 1 :]).lstrip("\n")


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise InvalidInputError("无法识别文本编码，请使用 UTF-8 或 GBK 编码的文件")


def extract_text_from_bytes(filename: str, data: bytes) -> str:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in SUPPORTED_UPLOAD_EXTENSIONS:
        raise InvalidInputError("仅支持 .md、.txt、.pdf、.docx 文件")
    if not data:
        raise InvalidInputError("文件内容为空")

    try:
        if suffix in {".md", ".markdown", ".txt"}:
            return _decode_text(data).strip()
        if suffix == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise InvalidInputError("暂不支持加密的 PDF 文件")
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
            return "\n\n".join(p for p in pages if p).strip()
        if suffix == ".docx":
            from docx import Document

            document = Document(io.BytesIO(data))
            parts = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
            for table in document.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))
            return "\n".join(parts).strip()
    except InvalidInputError:
        raise
    except Exception as exc:
        raise InvalidInputError(f"文件解析失败：{type(exc).__name__}: {exc}") from exc
    raise InvalidInputError("不支持的文件类型")


# ---------------------------------------------------------------------------
# 文档入库与维护
# ---------------------------------------------------------------------------
def _serialize_document(document: KnowledgeDocument, *, include_content: bool = False) -> dict:
    payload = {
        "id": document.id,
        "title": document.title,
        "category": document.category,
        "source": document.source,
        "filename": document.filename,
        "chunk_count": document.chunk_count,
        "content_length": len(document.content or ""),
        "created_at": iso(document.created_at),
        "creator": document.creator.display_name if document.creator else "系统内置",
    }
    if include_content:
        payload["content"] = document.content
    return payload


def list_documents(db: Session) -> list[dict]:
    documents = db.scalars(
        select(KnowledgeDocument)
        .options(joinedload(KnowledgeDocument.creator))
        .order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id.desc())
    ).unique().all()
    return [_serialize_document(document) for document in documents]


def _normalize_category(category: str | None) -> str:
    value = (category or "").strip() or "其他"
    if value not in KNOWLEDGE_CATEGORIES:
        raise InvalidInputError("资料分类不在可选范围内")
    return value


def _hash_content(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def create_document(
    db: Session,
    *,
    title: str,
    category: str,
    content: str,
    source: str = "",
    filename: str = "",
    created_by: User | None = None,
) -> dict:
    clean_title = (title or "").strip()
    clean_content = (content or "").strip()
    if not clean_title:
        raise InvalidInputError("资料标题不能为空")
    if not clean_content:
        raise InvalidInputError("资料内容不能为空")
    if len(clean_title) > 200:
        raise InvalidInputError("资料标题不能超过 200 个字符")
    if len(clean_content) > 300_000:
        raise InvalidInputError("资料内容过长（最多 30 万字符），请拆分后再上传")

    kb = require_knowledge_base()
    normalized_category = _normalize_category(category)
    content_hash = _hash_content(clean_content)
    duplicate = db.scalar(
        select(KnowledgeDocument).where(KnowledgeDocument.content_hash == content_hash).limit(1)
    )
    if duplicate is not None:
        raise ConflictError(f"相同内容的资料已存在：《{duplicate.title}》")

    safe_source = (source or clean_title).strip()[:255]
    safe_filename = (filename or "").strip()[:255]
    document = KnowledgeDocument(
        title=clean_title,
        category=normalized_category,
        source=safe_source,
        filename=safe_filename,
        content=clean_content,
        content_hash=content_hash,
        chunk_ids_json="[]",
        chunk_count=0,
        created_by=created_by.id if created_by is not None else None,
    )
    db.add(document)
    db.flush()

    is_markdown = safe_filename.lower().endswith((".md", ".markdown")) or not safe_filename
    ids: list[str] = []
    try:
        chunks = kb.split(
            clean_content,
            {
                "doc_id": str(document.id),
                "title": document.title,
                "category": document.category,
                "source": document.source,
            },
            is_markdown=is_markdown,
        )
        if not chunks:
            raise InvalidInputError("资料中未能提取出有效文本")
        for index, chunk in enumerate(chunks):
            chunk.metadata["chunk_index"] = index
        ids = [f"doc-{document.id}-{uuid.uuid4().hex[:16]}" for _ in chunks]
        kb.add_documents(chunks, ids)
        document.chunk_ids_json = json.dumps(ids, ensure_ascii=False)
        document.chunk_count = len(ids)
        db.commit()
        db.refresh(document)
        document.creator = created_by  # 避免刷新后立即访问懒加载属性
        return _serialize_document(document)
    except Exception:
        db.rollback()
        if ids:
            try:
                kb.delete(ids)
            except Exception:  # pragma: no cover - 清理失败仅记录
                logger.exception("清理未完成入库的向量失败")
        raise


def delete_document(db: Session, document_id: int) -> None:
    document = db.get(KnowledgeDocument, document_id)
    if document is None:
        raise NotFoundError("资料不存在")
    kb = require_knowledge_base()
    try:
        ids = json.loads(document.chunk_ids_json or "[]")
    except json.JSONDecodeError:
        ids = []
    if ids:
        kb.delete(ids)
    db.delete(document)
    db.commit()


def require_knowledge_base() -> KnowledgeBase:
    if _kb is None:
        detail = f"（{_kb_error}）" if _kb_error else ""
        raise AppError("知识库暂不可用，请检查 Chroma 初始化日志" + detail, status_code=503, code="rag_unavailable")
    return _kb


def search_knowledge(
    query: str,
    *,
    category: str | None = None,
    top_k: int = 4,
) -> list[dict]:
    clean_query = (query or "").strip()
    if not clean_query:
        raise InvalidInputError("检索问题不能为空")
    clean_category = (category or "").strip() or None
    if clean_category and clean_category not in KNOWLEDGE_CATEGORIES:
        raise InvalidInputError("资料分类不在可选范围内")
    kb = require_knowledge_base()
    try:
        return kb.search(clean_query, k=top_k, category=clean_category)
    except Exception as exc:
        logger.exception("知识库检索失败")
        raise AppError(f"知识库检索失败：{type(exc).__name__}", status_code=503, code="rag_failed") from exc


# ---------------------------------------------------------------------------
# 启动时导入 data/knowledge/*.md
# ---------------------------------------------------------------------------
def seed_from_directory(db: Session, kb: KnowledgeBase) -> None:
    settings = get_settings()
    directory = Path(settings.knowledge_dir)
    if not directory.exists():
        logger.warning("内置知识目录不存在：%s", directory)
        return
    files = sorted(
        [p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".markdown", ".txt"}]
    )
    for path in files:
        source = path.name
        exists = db.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.source == source).limit(1))
        if exists:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
            metadata, body = parse_front_matter(raw)
            title = metadata.get("title") or re.sub(r"^\d+[-_ ]*", "", path.stem)
            category = metadata.get("category") or "其他"
            if category not in KNOWLEDGE_CATEGORIES:
                category = "其他"
            create_document(
                db,
                title=title,
                category=category,
                content=body,
                source=source,
                filename=source,
            )
            logger.info("已导入内置资料：%s", title)
        except Exception:
            logger.exception("导入内置资料失败：%s", path)
            try:
                db.rollback()
            except Exception:
                pass


def ensure_vector_index(db: Session, kb: KnowledgeBase) -> None:
    """如果 Chroma 目录被清空但 SQLite 里仍有资料，则自动重建向量。"""
    if kb.count() > 0:
        return
    documents = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.id)).all()
    if not documents:
        return
    logger.info("Chroma 为空，开始从数据库重建 %s 条资料的向量索引", len(documents))
    for document in documents:
        try:
            chunks = kb.split(
                document.content,
                {
                    "doc_id": str(document.id),
                    "title": document.title,
                    "category": document.category,
                    "source": document.source,
                },
                is_markdown=document.filename.lower().endswith((".md", ".markdown")) or not document.filename,
            )
            if not chunks:
                continue
            for index, chunk in enumerate(chunks):
                chunk.metadata["chunk_index"] = index
            ids = [f"doc-{document.id}-{uuid.uuid4().hex[:16]}" for _ in chunks]
            kb.add_documents(chunks, ids)
            document.chunk_ids_json = json.dumps(ids, ensure_ascii=False)
            document.chunk_count = len(ids)
            db.commit()
        except Exception:
            logger.exception("重建资料向量失败：%s", document.title)
            db.rollback()
