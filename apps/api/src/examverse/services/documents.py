"""Private document processing: extract questions, match them against the
public bank, and keep any questions the document's own key makes scorable as
private questions for the uploader only."""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse.config import get_settings
from examverse.models import (
    Document,
    DocumentStatus,
    ExtractedQuestion,
    Origin,
    Question,
    QuestionChapter,
    QuestionStatus,
    SimilarityCategory,
)
from examverse.services import bank, classify, extract, similarity, text


async def process(session: AsyncSession, document_id: uuid.UUID) -> None:
    settings = get_settings()
    doc = await session.get(Document, document_id, with_for_update=True)
    if doc is None or doc.status == DocumentStatus.DONE:
        return
    doc.status = DocumentStatus.PROCESSING
    try:
        page_texts = extract.pages(doc.content, doc.mime)
    except extract.UnsupportedDocument as e:
        doc.status, doc.error = DocumentStatus.FAILED, str(e)
        return
    doc.pages = len(page_texts)
    items = extract.extract(page_texts)
    if not items:
        doc.status = DocumentStatus.FAILED
        doc.error = 'No numbered questions were found. Questions should start with "1.", "Q1)" or similar.'
        return

    rules = await bank.chapter_rules(session, doc.exam_id)
    names = {r.id: r.name.split(" › ")[-1] for r in rules}
    public = (
        (
            await session.execute(
                bank.with_relations(select(Question)).where(Question.exam_id == doc.exam_id, *bank.publicly_visible())
            )
        )
        .scalars()
        .all()
    )
    by_id = {str(q.id): q for q in public}
    fps = {
        str(q.id): similarity.fingerprint(
            q.qtype, q.stem, q.options, {str(t.chapter_id) for t in q.topics if t.verified}
        )
        for q in public
    }

    for item in items:
        proposal = classify.by_rules(item.stem, item.options, rules)
        chapters = {proposal.chapter_id} if proposal.chapter_id else set()
        spec = item.answer_spec()
        qtype = spec[0] if spec else ("NAT" if not item.options else "MCQ")
        fp = similarity.fingerprint(qtype, item.stem, item.options, chapters)
        key, match = similarity.best(
            fp, fps, near_threshold=settings.near_threshold, concept_threshold=settings.concept_threshold
        )
        shared = sorted(names[c] for c in (fp.chapters & fps[key].chapters)) if key else []
        row = ExtractedQuestion(
            document_id=doc.id,
            number=item.number,
            page=item.page,
            stem=item.stem[:8000],
            options=item.options,
            match_id=by_id[key].id if key and match.category != SimilarityCategory.NO_MATCH else None,
            match_category=match.category if key else SimilarityCategory.NO_MATCH,
            match_score=Decimal(str(match.score)),
            shared_chapters=shared,
        )
        if spec:
            private = Question(
                exam_id=doc.exam_id,
                qtype=spec[0],
                stem=item.stem[:8000],
                options=item.options,
                answer_spec=spec[1],
                marks=Decimal(1),
                negative_marks=Decimal("0.33") if spec[0] == "MCQ" else Decimal(0),
                origin=Origin.PRIVATE_UPLOAD,
                status=QuestionStatus.DRAFT,
                owner_id=doc.owner_id,
                norm_hash=text.content_hash(item.stem, item.options),
            )
            if proposal.chapter_id:
                private.topics.append(QuestionChapter(chapter_id=uuid.UUID(proposal.chapter_id), verified=False))
            session.add(private)
            await session.flush()
            row.question_id = private.id
        session.add(row)
    doc.status, doc.error = DocumentStatus.DONE, None
