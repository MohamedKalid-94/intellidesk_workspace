import logging
import os
import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

import db
from auth import get_access_token, get_current_user
from services.embeddings import EMBED_MODEL, EmbeddingError, embed
from services.ingestion import IngestionError, chunk_text, extract_text, is_pdf

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(get_current_user)])

MAX_BYTES = 10 * 1024 * 1024
MAX_CHUNKS = 300


def _safe_name(name: str | None) -> str:
    base = os.path.basename((name or "").replace("\\", "/")) or "document.pdf"
    return re.sub(r"[^\w.\- ]", "_", base)[:200]


@router.post("/api/documents", status_code=201)
async def upload_document(
    file: UploadFile,
    project_id: Annotated[UUID, Form()],
    token: str = Depends(get_access_token),
):
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="The file is larger than 10 MB.")
    if not is_pdf(data):
        raise HTTPException(status_code=415, detail="Only PDF files are supported.")

    try:
        text, pages = await run_in_threadpool(extract_text, data)
    except IngestionError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    chunks = chunk_text(text)
    if len(chunks) > MAX_CHUNKS:
        raise HTTPException(status_code=413, detail=f"This document is too long (more than {MAX_CHUNKS} chunks).")

    try:
        vectors = await embed(chunks, task_type="RETRIEVAL_DOCUMENT")
    except EmbeddingError:
        logger.exception("Embedding failed")
        raise HTTPException(status_code=503, detail="The embedding service is unavailable. Please try again shortly.")

    name = _safe_name(file.filename)
    rows = [
        {
            "project_id": str(project_id),
            "file_name": name,
            "chunk_index": index,
            "content": chunk,
            "embedding": vector,
            "embedding_model": EMBED_MODEL,
        }
        for index, (chunk, vector) in enumerate(zip(chunks, vectors))
    ]

    try:
        await db.replace_document(token, str(project_id), name, rows)
    except db.DatabaseError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    return {"file_name": name, "pages": pages, "chunks": len(rows)}