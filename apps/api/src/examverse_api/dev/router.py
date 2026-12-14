"""Development/test-only mailbox. Mounted by `create_app` only when environment is development or test, so the
route does not exist in staging or production (a test asserts this). Lets developers and E2E tests read the
verification, reset and guardian-invite links that DevMailer stored instead of sending."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from examverse_api.core.deps import SessionDep, public_route
from examverse_api.core.envelope import Envelope, ok
from examverse_api.platform.models import Notification

router = APIRouter(prefix="/dev", tags=["dev"])


@router.get("/mailbox", dependencies=[Depends(public_route)], response_model=Envelope[list[dict[str, Any]]])
async def mailbox(
    db: SessionDep,
    to: Annotated[str, Query(min_length=3, max_length=254)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> Envelope[list[dict[str, Any]]]:
    rows = (
        (
            await db.execute(
                select(Notification)
                .where(Notification.channel == "EMAIL", Notification.payload["to"].astext == to)
                .order_by(Notification.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return ok(
        [{"template_key": n.template_key, "payload": n.payload, "created_at": n.created_at.isoformat()} for n in rows]
    )
