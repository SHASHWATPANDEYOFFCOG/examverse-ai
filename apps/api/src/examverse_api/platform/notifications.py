"""Outgoing notifications. M1 has no email provider: in development/test the DevMailer stores the message in
`platform.notifications` so the developer (and E2E tests, via the dev-only mailbox route) can read it. Production
refuses to send until a provider is configured (no silent loss, no fake delivery)."""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.errors import Problem
from examverse_api.core.ids import utcnow
from examverse_api.platform.models import Notification


class Mailer(Protocol):
    async def send(
        self, session: AsyncSession, *, user_id: uuid.UUID, to: str, template_key: str, data: dict[str, Any]
    ) -> None: ...


class DevMailer:
    async def send(
        self, session: AsyncSession, *, user_id: uuid.UUID, to: str, template_key: str, data: dict[str, Any]
    ) -> None:
        session.add(
            Notification(
                user_id=user_id,
                channel="EMAIL",
                template_key=template_key,
                payload={"to": to, **data},
                status="SENT",
                sent_at=utcnow(),
            )
        )


class UnconfiguredMailer:
    async def send(
        self, session: AsyncSession, *, user_id: uuid.UUID, to: str, template_key: str, data: dict[str, Any]
    ) -> None:
        raise Problem(503, "email_unavailable", "Email delivery is not configured yet.")
