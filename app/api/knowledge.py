"""校园知识库接口：全员可检索，教师可上传/删除。"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_teacher, get_current_user
from app.errors import AppError
from app.models import User
from app.schemas import KnowledgeDocumentCreate
from app.services import knowledge as knowledge_service
from app.services.audit import log_audit

router = APIRouter(prefix="/api/knowledge", tags=["校园知识库"])


@router.get("/search", summary="知识库检索（RAG）")
def search(
    q: str = Query(..., min_length=1, max_length=500),
    category: Optional[str] = Query(default=None, max_length=50),
    top_k: int = Query(default=4, ge=1, le=8),
    _user: User = Depends(get_current_user),
):
    results = knowledge_service.search_knowledge(q, category=category, top_k=top_k)
    return {"results": results, "count": len(results), "query": q}


@router.get("/documents", summary="知识库资料列表")
def documents(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = knowledge_service.list_documents(db)
    return {"documents": items, "count": len(items), "categories": knowledge_service.KNOWLEDGE_CATEGORIES}


@router.post("/documents", status_code=status.HTTP_201_CREATED, summary="粘贴文本入库（教师）")
def create_text_document(
    payload: KnowledgeDocumentCreate,
    request: Request,
    user: User = Depends(get_current_teacher),
    db: Session = Depends(get_db),
):
    document = knowledge_service.create_document(
        db,
        title=payload.title,
        category=payload.category,
        content=payload.content,
        source=payload.source or payload.title,
        filename="",
        created_by=user,
    )
    log_audit(db, "knowledge.create", {"document_id": document["id"], "title": document["title"]}, user=user, request=request)
    return {"message": f"《{document['title']}》已入库并完成向量索引", "document": document}


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED, summary="上传文件入库（教师）")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(default=""),
    category: str = Form(default=""),
    user: User = Depends(get_current_teacher),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    original_filename = Path(file.filename or "upload").name
    suffix = Path(original_filename).suffix.lower()
    if suffix not in knowledge_service.SUPPORTED_UPLOAD_EXTENSIONS:
        await file.close()
        raise AppError("仅支持 .md、.txt、.pdf、.docx 文件", status_code=415, code="unsupported_file")

    limit = settings.max_upload_mb * 1024 * 1024
    try:
        data = await file.read(limit + 1)
    finally:
        await file.close()
    if len(data) > limit:
        raise AppError(f"文件不能超过 {settings.max_upload_mb} MB", status_code=413, code="file_too_large")

    extracted = knowledge_service.extract_text_from_bytes(original_filename, data)
    if suffix in {".md", ".markdown", ".txt"}:
        front_matter, body = knowledge_service.parse_front_matter(extracted)
    else:
        front_matter, body = {}, extracted

    final_title = (title or front_matter.get("title") or Path(original_filename).stem).strip()[:200]
    final_category = (category or front_matter.get("category") or "其他").strip()
    if final_category not in knowledge_service.KNOWLEDGE_CATEGORIES:
        final_category = "其他"
    final_content = (body or extracted).strip()

    document = knowledge_service.create_document(
        db,
        title=final_title,
        category=final_category,
        content=final_content,
        source=f"上传文件：{original_filename}",
        filename=original_filename,
        created_by=user,
    )
    log_audit(
        db,
        "knowledge.upload",
        {"document_id": document["id"], "title": document["title"], "filename": original_filename},
        user=user,
        request=request,
    )
    return {"message": f"《{document['title']}》已成功上传并入库", "document": document}


@router.delete("/documents/{document_id}", summary="删除资料（教师）")
def delete_document(
    document_id: int,
    request: Request,
    user: User = Depends(get_current_teacher),
    db: Session = Depends(get_db),
):
    knowledge_service.delete_document(db, document_id)
    log_audit(db, "knowledge.delete", {"document_id": document_id}, user=user, request=request)
    return {"message": "资料已从知识库删除"}
