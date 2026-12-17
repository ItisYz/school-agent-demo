"""Chroma 向量库封装与文本切分。"""
from __future__ import annotations

import logging

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from app.config import get_settings
from app.rag.embeddings import build_embeddings
from app.utils import now_local

logger = logging.getLogger(__name__)

CHUNK_SIZE = 650
CHUNK_OVERLAP = 80


def _fallback_splitter() -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", "。", "；", "，", " ", ""],
        length_function=len,
    )


def _markdown_splitter() -> MarkdownHeaderTextSplitter:
    return MarkdownHeaderTextSplitter(
        headers_to_split_on=[
            ("#", "h1"),
            ("##", "h2"),
            ("###", "h3"),
        ],
        strip_headers=False,
    )


class KnowledgeBase:
    """负责文档切分、向量化和相似度检索。"""

    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self.embeddings = build_embeddings(self.settings)
        self.store = Chroma(
            collection_name=self.settings.chroma_collection,
            embedding_function=self.embeddings,
            persist_directory=str(self.settings.chroma_dir),
            # Chroma 1.x 推荐通过 configuration 指定距离度量
            collection_configuration={"hnsw": {"space": "cosine"}},
        )

    def count(self) -> int:
        try:
            return int(self.store._collection.count())  # noqa: SLF001 - langchain_chroma 未暴露 count 方法
        except Exception:  # pragma: no cover - 取决于 Chroma 版本
            return 0

    def split(
        self,
        text: str,
        base_metadata: dict | None = None,
        *,
        is_markdown: bool = False,
    ) -> list[Document]:
        """先按 Markdown 标题分层，再按长度切块；普通文本直接按长度切。"""
        text = (text or "").strip()
        if not text:
            return []
        base_metadata = {k: v for k, v in (base_metadata or {}).items() if v is not None}
        sections: list[Document]
        if is_markdown:
            try:
                sections = _markdown_splitter().split_text(text)
            except Exception:
                logger.exception("Markdown 标题切分失败，退回普通切分")
                sections = [Document(page_content=text)]
        else:
            sections = [Document(page_content=text)]

        # 统一补齐基础元数据，再对过长段落做二次切分
        prepared: list[Document] = []
        for section in sections:
            metadata = dict(base_metadata)
            for key, value in (section.metadata or {}).items():
                if isinstance(value, (str, int, float, bool)):
                    metadata[key] = value
            prepared.append(Document(page_content=section.page_content, metadata=metadata))

        splitter = _fallback_splitter()
        chunks = splitter.split_documents(prepared) if prepared else []
        cleaned: list[Document] = []
        for chunk in chunks:
            if chunk.page_content and chunk.page_content.strip():
                cleaned.append(Document(page_content=chunk.page_content.strip(), metadata=chunk.metadata))
        return cleaned

    def add_documents(self, documents: list[Document], ids: list[str]) -> list[str]:
        if not documents:
            return []
        if len(documents) != len(ids):
            raise ValueError("documents 与 ids 数量不一致")
        return self.store.add_documents(documents=documents, ids=ids)

    def delete(self, ids: list[str]) -> None:
        if ids:
            self.store.delete(ids=list(ids))

    def search(
        self,
        query: str,
        *,
        k: int | None = None,
        category: str | None = None,
    ) -> list[dict]:
        top_k = k or self.settings.rag_top_k
        search_filter = {"category": category} if category else None
        try:
            pairs = self.store.similarity_search_with_score(
                query,
                k=max(top_k * 2, top_k),
                filter=search_filter,
            )
        except Exception:
            logger.exception("Chroma 检索失败")
            raise
        results: list[dict] = []
        seen: set[str] = set()
        for document, distance in pairs:
            try:
                relevance = float(1.0 - float(distance))
            except (TypeError, ValueError):
                relevance = 0.0
            if relevance < self.settings.rag_min_score:
                continue
            metadata = document.metadata or {}
            unique_key = str(metadata.get("doc_id")) + ":" + str(metadata.get("chunk_index"))
            if unique_key in seen:
                continue
            seen.add(unique_key)
            results.append(
                {
                    "title": metadata.get("title", "未命名资料"),
                    "category": metadata.get("category", "其他"),
                    "source": metadata.get("source", ""),
                    "doc_id": metadata.get("doc_id"),
                    "chunk_index": metadata.get("chunk_index", 0),
                    "content": document.page_content.strip(),
                    "relevance": round(max(0.0, min(1.0, relevance)), 3),
                }
            )
            if len(results) >= top_k:
                break
        return results


def document_metadata(document_id: int, title: str, category: str, source: str, index: int) -> dict:
    return {
        "doc_id": str(document_id),
        "title": title,
        "category": category,
        "source": source or title,
        "chunk_index": index,
        "ingested_at": now_local().isoformat(timespec="seconds"),
    }
