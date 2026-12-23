"""Private document uploads (processing mode A)."""

import hashlib
import uuid
from collections import Counter
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from examverse import audit, schemas
from examverse.config import get_settings
from examverse.deps import CurrentUser, Session
from examverse.errors import Problem
from examverse.models import Document, Exam, ExtractedQuestion, Question
from examverse.services import bank, extract, jobs

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


def _summary(d: Document, slug: str, counts: dict[str, int] | None = None) -> schemas.DocumentOut:
    return schemas.DocumentOut(
        id=d.id,
        filename=d.filename,
        size_bytes=d.size_bytes,
        status=d.status,
        error=d.error,
        pages=d.pages,
        created_at=d.created_at,
        exam_slug=slug,
        counts=counts or {},
    )


@router.post("", response_model=schemas.DocumentOut, status_code=202)
async def upload(
    session: Session, user: CurrentUser, exam_id: Annotated[uuid.UUID, Form()], file: Annotated[UploadFile, File()]
) -> schemas.DocumentOut:
    s = get_settings()
    exam = await session.get(Exam, exam_id)
    if exam is None:
        raise Problem(404, "Exam not found")
    data = await file.read(s.max_upload_bytes + 1)
    if len(data) > s.max_upload_bytes:
        raise Problem(413, "File too large", f"The limit is {s.max_upload_bytes // (1024 * 1024)} MB")
    if not data:
        raise Problem(422, "The file is empty")
    try:
        mime = extract.sniff(data, file.filename or "")
    except extract.UnsupportedDocument as e:
        raise Problem(415, "Unsupported file", str(e)) from e
    count = await session.scalar(select(func.count()).where(Document.owner_id == user.id)) or 0
    if count >= s.max_documents_per_user:
        raise Problem(429, "Upload limit reached", "Delete an older document first")
    digest = hashlib.sha256(data).hexdigest()
    if existing := await session.scalar(
        select(Document).where(Document.owner_id == user.id, Document.sha256 == digest)
    ):
        return _summary(existing, exam.slug)
    name = (file.filename or "document").replace("\\", "/").rsplit("/", 1)[-1][:255]
    doc = Document(
        owner_id=user.id, exam_id=exam.id, filename=name, mime=mime, size_bytes=len(data), sha256=digest, content=data
    )
    session.add(doc)
    await session.flush()
    await jobs.enqueue(session, "process_document", {"document_id": str(doc.id)}, dedupe_key=f"doc:{doc.id}")
    audit.record(session, user.id, "document.uploaded", "document", doc.id, size=len(data), mime=mime)
    await session.commit()
    return _summary(doc, exam.slug)


@router.get("", response_model=list[schemas.DocumentOut])
async def list_documents(session: Session, user: CurrentUser) -> list[schemas.DocumentOut]:
    rows = (
        await session.execute(
            select(Document, Exam.slug)
            .join(Exam, Exam.id == Document.exam_id)
            .where(Document.owner_id == user.id)
            .order_by(Document.created_at.desc())
        )
    ).all()
    counts: dict[uuid.UUID, Counter[str]] = {}
    for doc_id, cat in (
        await session.execute(
            select(ExtractedQuestion.document_id, ExtractedQuestion.match_category).where(
                ExtractedQuestion.document_id.in_([d.id for d, _ in rows])
            )
        )
    ).all():
        counts.setdefault(doc_id, Counter())[cat.value] += 1
    return [_summary(d, slug, dict(counts.get(d.id, {}))) for d, slug in rows]


@router.get("/{document_id}", response_model=schemas.DocumentOut)
async def get_document(document_id: uuid.UUID, session: Session, user: CurrentUser) -> schemas.DocumentOut:
    doc = await session.get(Document, document_id)
    if doc is None or doc.owner_id != user.id:
        raise Problem(404, "Document not found")
    exam = await session.get(Exam, doc.exam_id)
    assert exam is not None
    items = (
        await session.scalars(
            select(ExtractedQuestion)
            .where(ExtractedQuestion.document_id == doc.id)
            .options(selectinload(ExtractedQuestion.match).selectinload(Question.paper))
            .order_by(ExtractedQuestion.number)
        )
    ).all()
    match_ids = [i.match_id for i in items if i.match_id]
    visible = (
        set(await session.scalars(select(Question.id).where(Question.id.in_(match_ids), *bank.publicly_visible())))
        if match_ids
        else set()
    )
    out = _summary(doc, exam.slug, dict(Counter(i.match_category.value for i in items)))
    out.questions = [
        schemas.ExtractedOut(
            id=i.id,
            number=i.number,
            page=i.page,
            stem=i.stem,
            options=[schemas.Option(**o) for o in i.options],
            has_key=i.question_id is not None,
            match_category=i.match_category,
            match_score=i.match_score,
            match=bank.similar_out(i.match, i.match_category, i.match_score)
            if i.match and i.match.id in visible
            else None,
            shared_chapters=i.shared_chapters,
        )
        for i in items
    ]
    return out


@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: uuid.UUID, session: Session, user: CurrentUser) -> None:
    doc = await session.get(Document, document_id)
    if doc is None or doc.owner_id != user.id:
        raise Problem(404, "Document not found")
    private = await session.scalars(
        select(ExtractedQuestion.question_id).where(
            ExtractedQuestion.document_id == doc.id, ExtractedQuestion.question_id.is_not(None)
        )
    )
    for qid in list(private):
        if q := await session.get(Question, qid):
            await session.delete(q)
    await session.delete(doc)
    audit.record(session, user.id, "document.deleted", "document", document_id)
    await session.commit()
