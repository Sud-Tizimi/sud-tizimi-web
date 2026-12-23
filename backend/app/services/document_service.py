"""Document service — upload, list, download, delete, attach, detach.

Per-user data isolation:
  * Viewing (get, download, analyse) is open to the uploader and to the judge
    and assistant of the case the document is attached to.
  * ``list_documents`` defaults to ``scope='mine'`` (uploader_id == me). A
    judge can pass ``scope='all'`` to also see documents of assigned cases.
  * Changing (delete, attach, detach) is open to the uploader and to the judge
    of the document's case.
  * An approved case is read-only. While a case is under review only its judge
    may change its documents.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence

import aiofiles
from fastapi import HTTPException, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..core.enums import (
    ActivityType,
    CaseStatus,
    DocumentFileType,
    UserRole,
)
from ..core.ids import gen_document_id
from ..core.storage import (
    build_storage_path,
    delete_file_silently,
    ensure_storage_root,
    relative_to_root,
    resolve_storage_path,
)
from ..db.models.case import Case
from ..db.models.document import Document
from ..db.models.user import User
from . import activity_service, case_service, classification_service
from .ai_law.document_loader import DocumentExtractionError, extract_text_for_analysis


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _file_type_for_name(name: str) -> Optional[DocumentFileType]:
    ext = name.lower().split(".")[-1] if "." in name else ""
    if ext == "pdf":
        return DocumentFileType.PDF
    if ext == "docx":
        return DocumentFileType.DOCX
    if ext in ("jpg", "jpeg"):
        return DocumentFileType.JPG
    if ext == "png":
        return DocumentFileType.PNG
    return None


async def _read_into_storage(
    file: UploadFile, dest: Path, max_bytes: int
) -> int:
    """Stream the upload to disk, enforcing ``max_bytes``.

    Raises 413 if the file exceeds the cap. Returns the byte count written.
    """
    ensure_storage_root()
    written = 0
    chunk_size = 64 * 1024
    # Never expose a partially written upload under the final storage path.
    # ``document_id`` makes the final name unique; the extra suffix isolates
    # interrupted writes until every chunk has reached disk.
    temporary_dest = dest.with_name(f".{dest.name}.{uuid.uuid4().hex}.partial")
    try:
        async with aiofiles.open(temporary_dest, "wb") as f:
            while True:
                chunk = await file.read(chunk_size)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"file_too_large:max_{max_bytes}_bytes",
                    )
                await f.write(chunk)
        # Atomic rename: a Document row is created only after the complete
        # file is available at its final path.
        temporary_dest.replace(dest)
    except BaseException:
        delete_file_silently(temporary_dest)
        raise
    return written


def _public(doc: Document, uploader_name: str = "") -> dict:
    """Shape a Document ORM row into the camelCase JSON response."""
    return {
        "id": doc.id,
        "caseId": doc.case_id,
        "uploaderId": doc.uploader_id,
        "uploaderName": uploader_name,
        "fileName": doc.file_name,
        "fileType": doc.file_type.value if hasattr(doc.file_type, "value") else doc.file_type,
        "size": doc.size_bytes,
        "category": doc.category.value if hasattr(doc.category, "value") else doc.category,
        "detectedType": doc.detected_type.value if hasattr(doc.detected_type, "value") else doc.detected_type,
        "detectedTypeLabel": doc.detected_type_label,
        "aiConfidence": doc.ai_confidence,
        "uploadedAt": doc.uploaded_at,
    }


async def _uploader_name(session: AsyncSession, uploader_id: str) -> str:
    user = await session.get(User, uploader_id)
    return user.full_name if user else ""


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

async def upload_document(
    session: AsyncSession,
    *,
    actor: User,
    file: UploadFile,
    case_id: Optional[str] = None,
) -> Document:
    """Upload a single file. Returns the persisted Document.

    The case is optional: when ``case_id`` is None the document is created
    as an orphan and surfaces in ``/api/documents?scope=mine`` with
    ``caseId=null``. The client can later attach it via
    ``POST /api/documents/{id}/attach``.
    """
    settings = get_settings()
    allowed_exts = settings.allowed_upload_extensions_tuple
    max_bytes = settings.max_upload_bytes

    if not file.filename:
        raise HTTPException(status_code=400, detail="empty_filename")
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"unsupported_extension:{ext}",
        )
    file_type = _file_type_for_name(file.filename)
    if file_type is None:
        raise HTTPException(status_code=400, detail="unsupported_extension")

    if case_id is not None:
        # Scope check: the case must be in the actor's scope.
        case = await case_service.get_case_in_scope(session, case_id, actor)
        _assert_case_open(case, actor)

    doc_id = gen_document_id()
    dest = build_storage_path(actor.id, doc_id, ext)
    written = await _read_into_storage(file, dest, max_bytes)
    # Classify before persisting so the row is fully populated.
    classification = await classification_service.classify_file(
        file.filename, file_type, dest
    )

    doc = Document(
        id=doc_id,
        case_id=case_id,
        uploader_id=actor.id,
        file_name=file.filename,
        file_type=file_type,
        size_bytes=written,
        storage_path=relative_to_root(dest),
        category=classification.category,
        detected_type=classification.detected_type,
        detected_type_label=classification.detected_type_label,
        ai_confidence=classification.ai_confidence,
        uploaded_at=datetime.utcnow(),
    )
    session.add(doc)
    await session.flush()

    # Side effects: activity event in the case (if attached), and an
    # automatic draft → uploaded transition when the case is empty.
    if case_id is not None:
        await activity_service.record_event(
            session,
            case_id=case_id,
            type=ActivityType.DOCUMENT_ADDED,
            actor_id=actor.id,
            message_key="activity.document_added",
            meta={"fileName": file.filename, "size": written},
        )
        await _mark_uploaded(session, case, actor)

    return doc


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------

async def list_documents(
    session: AsyncSession,
    *,
    actor: User,
    scope: str = "mine",
    case_id: Optional[str] = None,
) -> list[Document]:
    """Return documents visible to ``actor``.

    - ``scope='mine'``  → only the actor's uploads.
    - ``scope='all'``   → own uploads plus documents of the judge's assigned
      cases (judges only; assistants 403).
    - ``case_id='…'``   → only docs attached to that case (still scoped).
    """
    stmt = select(Document)
    if case_id is not None:
        # Scope check the case first.
        await case_service.get_case_in_scope(session, case_id, actor)
        stmt = stmt.where(Document.case_id == case_id)
    elif scope == "all":
        if actor.role != UserRole.JUDGE:
            raise HTTPException(status_code=403, detail="forbidden")
        assigned = select(Case.id).where(Case.assigned_judge_id == actor.id)
        stmt = stmt.where(
            or_(Document.uploader_id == actor.id, Document.case_id.in_(assigned))
        )
    else:
        # Default: only the actor's uploads.
        stmt = stmt.where(Document.uploader_id == actor.id)
    stmt = stmt.order_by(Document.uploaded_at.desc())
    res = await session.execute(stmt)
    return list(res.scalars().all())


async def count_documents_by_case(
    session: AsyncSession, case_ids: Sequence[str]
) -> dict[str, int]:
    if not case_ids:
        return {}
    res = await session.execute(
        select(Document.case_id, func.count())
        .where(Document.case_id.in_(case_ids))
        .group_by(Document.case_id)
    )
    return {case_id: count for case_id, count in res.all()}


async def list_documents_for_case(
    session: AsyncSession, *, actor: User, case_id: str
) -> list[Document]:
    """All docs attached to a case, after the scope check."""
    await case_service.get_case_in_scope(session, case_id, actor)
    res = await session.execute(
        select(Document)
        .where(Document.case_id == case_id)
        .order_by(Document.uploaded_at.asc())
    )
    return list(res.scalars().all())


# ---------------------------------------------------------------------------
# Single
# ---------------------------------------------------------------------------

def _assert_case_open(case: Case, actor: User) -> None:
    """409 when the case's documents can no longer be changed by ``actor``."""
    if case.status == CaseStatus.APPROVED:
        raise HTTPException(status_code=409, detail="case_locked:approved")
    if case.status == CaseStatus.UNDER_REVIEW and case.assigned_judge_id != actor.id:
        raise HTTPException(status_code=409, detail="case_locked:under_review")


async def _mark_uploaded(session: AsyncSession, case: Case, actor: User) -> None:
    """Move a draft case to ``uploaded`` once it has its first document."""
    if case.status != CaseStatus.DRAFT:
        return
    case.status = CaseStatus.UPLOADED
    case.updated_at = datetime.utcnow()
    await session.flush()
    await activity_service.record_event(
        session,
        case_id=case.id,
        type=ActivityType.DOCUMENTS_UPLOADED,
        actor_id=actor.id,
        message_key="activity.documents_uploaded",
        meta={"count": 1},
    )


async def get_document_in_scope(
    session: AsyncSession, *, actor: User, document_id: str
) -> Document:
    """Fetch a document the actor may view, else 404 (existence is not leaked)."""
    doc = await session.get(Document, document_id)
    if doc is not None:
        if doc.uploader_id == actor.id:
            return doc
        case = await session.get(Case, doc.case_id) if doc.case_id else None
        if case is not None and actor.id in (case.assigned_judge_id, case.assistant_id):
            return doc
    raise HTTPException(status_code=404, detail="document_not_found")


async def _get_document_for_change(
    session: AsyncSession, *, actor: User, document_id: str
) -> Document:
    """Fetch a document the actor may change, checking its case is not locked."""
    doc = await get_document_in_scope(session, actor=actor, document_id=document_id)
    case = await session.get(Case, doc.case_id) if doc.case_id else None
    is_case_judge = case is not None and case.assigned_judge_id == actor.id
    if doc.uploader_id != actor.id and not is_case_judge:
        raise HTTPException(status_code=403, detail="forbidden")
    if case is not None:
        _assert_case_open(case, actor)
    return doc


async def get_document_for_download(
    session: AsyncSession, *, actor: User, document_id: str
) -> tuple[Document, Path]:
    """Resolve a document to its on-disk path after a permission check."""
    doc = await get_document_in_scope(session, actor=actor, document_id=document_id)
    try:
        path = resolve_storage_path(doc.storage_path)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="file_missing")
    if not path.exists():
        # Seeded files don't have real on-disk bytes. Surface a 410 to
        # distinguish from a permission error.
        raise HTTPException(status_code=410, detail="seeded_file_no_bytes")
    return doc, path


async def get_document_text(
    session: AsyncSession, *, actor: User, document_id: str
) -> tuple[str, str]:
    """Return ``(text, method)`` after a permission check.

    ``method`` is ``text`` or ``ocr``. A readable file without any text yields
    an empty string; a damaged one is a 422.
    """
    doc, path = await get_document_for_download(
        session, actor=actor, document_id=document_id
    )
    try:
        content = await asyncio.to_thread(path.read_bytes)
        extracted = await extract_text_for_analysis(content, path, doc.file_name)
    except DocumentExtractionError:
        return "", "text"
    except Exception as exc:  # noqa: BLE001 — damaged or mislabelled file
        raise HTTPException(status_code=422, detail="file_unreadable") from exc
    return extracted.text, extracted.extraction_method


async def delete_document(
    session: AsyncSession, *, actor: User, document_id: str
) -> None:
    doc = await _get_document_for_change(session, actor=actor, document_id=document_id)
    try:
        path = resolve_storage_path(doc.storage_path)
        delete_file_silently(path)
    except FileNotFoundError:
        pass
    # Capture audit fields before the row is gone.
    case_id = doc.case_id
    file_name = doc.file_name
    await session.delete(doc)
    await session.flush()
    if case_id:
        await activity_service.record_event(
            session,
            case_id=case_id,
            type=ActivityType.DOCUMENT_REMOVED,
            actor_id=actor.id,
            message_key="activity.document_removed",
            meta={"fileName": file_name},
        )


# ---------------------------------------------------------------------------
# Attach / detach
# ---------------------------------------------------------------------------

async def attach_document(
    session: AsyncSession, *, actor: User, document_id: str, case_id: str
) -> Document:
    doc = await _get_document_for_change(session, actor=actor, document_id=document_id)
    case = await case_service.get_case_in_scope(session, case_id, actor)
    _assert_case_open(case, actor)
    doc.case_id = case.id
    case.updated_at = datetime.utcnow()
    await session.flush()
    await activity_service.record_event(
        session,
        case_id=case.id,
        type=ActivityType.DOCUMENT_ADDED,
        actor_id=actor.id,
        message_key="activity.document_added",
        meta={"fileName": doc.file_name, "attached": True},
    )
    await _mark_uploaded(session, case, actor)
    return doc


async def detach_document(
    session: AsyncSession, *, actor: User, document_id: str
) -> Document:
    doc = await _get_document_for_change(session, actor=actor, document_id=document_id)
    if doc.case_id is None:
        # Already orphan.
        return doc
    case_id = doc.case_id
    file_name = doc.file_name
    doc.case_id = None
    await session.flush()
    await activity_service.record_event(
        session,
        case_id=case_id,
        type=ActivityType.DOCUMENT_REMOVED,
        actor_id=actor.id,
        message_key="activity.document_removed",
        meta={"fileName": file_name, "detached": True},
    )
    return doc


async def shape_for_response(
    session: AsyncSession, docs: Sequence[Document]
) -> list[dict]:
    """Resolve uploader display names in one query, then return public dicts."""
    if not docs:
        return []
    uploader_ids = {d.uploader_id for d in docs}
    res = await session.execute(
        select(User.id, User.full_name).where(User.id.in_(uploader_ids))
    )
    name_by_id = {row[0]: row[1] for row in res.all()}
    return [_public(d, name_by_id.get(d.uploader_id, "")) for d in docs]
