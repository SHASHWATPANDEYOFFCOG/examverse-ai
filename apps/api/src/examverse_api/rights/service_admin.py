"""Staff side of the rights register (CONTENT_RIGHTS_POLICY §2–§3, spec F).

A source starts as RIGHTS_UNKNOWN and only moves through the transitions below. Every move that makes content
publicly displayable needs ADMIN or SUPER_ADMIN and the evidence for that kind of right; nothing here treats a
website's copyright notice as permission. Restoring a removed source is a takedown-workflow action (M3).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from examverse_api.core.errors import Problem
from examverse_api.core.ids import utcnow
from examverse_api.rights.models import PUBLIC_RIGHTS, QuestionSource, RightsStatus

S = RightsStatus

TRANSITIONS: dict[str, frozenset[str]] = {
    S.RIGHTS_UNKNOWN: frozenset({S.PRIVATE_PROCESSING_ONLY, S.RIGHTS_REJECTED}),
    S.PRIVATE_PROCESSING_ONLY: frozenset(PUBLIC_RIGHTS | {S.RIGHTS_REJECTED}),
    S.PUBLIC_DOMAIN_VERIFIED: frozenset({S.TAKEDOWN_PENDING}),
    S.OPEN_LICENSE_VERIFIED: frozenset({S.TAKEDOWN_PENDING}),
    S.OFFICIAL_PERMISSION_VERIFIED: frozenset({S.TAKEDOWN_PENDING, S.PRIVATE_PROCESSING_ONLY}),
    S.COMMERCIAL_LICENSE_VERIFIED: frozenset({S.TAKEDOWN_PENDING, S.PRIVATE_PROCESSING_ONLY}),
    S.TAKEDOWN_PENDING: frozenset({S.REMOVED}),
}
# The only move a CONTENT_MANAGER may make: confirm a source may be processed privately (never shown).
CONTENT_MANAGER_MOVES = frozenset({(S.RIGHTS_UNKNOWN, S.PRIVATE_PROCESSING_ONLY)})


@dataclass(frozen=True)
class Evidence:
    permission_document_key: str | None = None
    licence_name: str | None = None
    licence_url: str | None = None
    licence_version: str | None = None
    legal_signoff_ref: str | None = None
    site_policy_url: str | None = None


@dataclass(frozen=True)
class Grant:
    allows_public_display: bool
    allows_commercial_use: bool
    allows_redistribution: bool
    allows_ai_processing: bool
    allows_derivatives: bool
    geographic_scope: list[str]
    rights_expires_at: datetime | None


def check_evidence(to: str, ev: Evidence) -> None:
    """The evidence each verified status needs (CONTENT_RIGHTS_POLICY §3)."""
    missing: str | None = None
    if to == S.OFFICIAL_PERMISSION_VERIFIED:
        if not ev.permission_document_key:
            missing = "the stored permission document"
        elif ev.site_policy_url and not ev.legal_signoff_ref:
            missing = "a legal sign-off reference (a site policy alone is not permission)"
    elif to == S.COMMERCIAL_LICENSE_VERIFIED:
        if not ev.permission_document_key:
            missing = "the stored licence agreement"
    elif to == S.OPEN_LICENSE_VERIFIED:
        if not (ev.licence_url and ev.licence_name and ev.licence_version):
            missing = "the licence name, version and URL"
    elif to == S.PUBLIC_DOMAIN_VERIFIED and not (ev.permission_document_key or ev.licence_url):
        missing = "a stored evidence document or an evidence URL"
    if missing:
        raise Problem(422, "evidence_required", f"Moving to {to} needs {missing}.")


def transition(
    source: QuestionSource,
    to: str,
    *,
    actor_id: uuid.UUID,
    is_admin: bool,
    evidence: Evidence,
    grant: Grant | None,
) -> None:
    current = source.rights_status
    if to not in TRANSITIONS.get(current, frozenset()):
        raise Problem(409, "invalid_transition", f"A source cannot move from {current} to {to}.")
    if not is_admin and (current, to) not in CONTENT_MANAGER_MOVES:
        raise Problem(403, "forbidden", "Only an admin can make this rights decision.")
    if to in PUBLIC_RIGHTS:
        check_evidence(to, evidence)
        if grant is None:
            raise Problem(422, "grant_required", "State what the right allows: display, scope and expiry.")
        if grant.rights_expires_at is not None and grant.rights_expires_at <= utcnow():
            raise Problem(422, "grant_expired", "The expiry date is already in the past.")
        for field, value in vars(evidence).items():
            if value is not None:
                setattr(source, field, value)
        for field, value in vars(grant).items():
            setattr(source, field, value)
        source.approved_by = actor_id
        source.approved_at = utcnow()
    elif to in (S.PRIVATE_PROCESSING_ONLY, S.TAKEDOWN_PENDING, S.REMOVED, S.RIGHTS_REJECTED):
        # Leaving a verified status withdraws every public permission at once; approval history stays in the audit log.
        source.allows_public_display = False
        source.allows_redistribution = False
        source.allows_commercial_use = False
        source.allows_derivatives = False
        source.approved_by = None
        source.approved_at = None
    source.rights_status = to


async def require_sources(db: AsyncSession, ids: set[uuid.UUID], *, demo: bool) -> None:
    """Every id names a live source of the same demo-ness (demo content stays quarantined) that is not a private
    upload source."""
    if not ids:
        return
    found = (
        await db.execute(
            select(func.count()).where(
                QuestionSource.id.in_(ids),
                QuestionSource.deleted_at.is_(None),
                QuestionSource.is_demo.is_(demo),
                QuestionSource.source_kind != "STUDENT_UPLOAD",
            )
        )
    ).scalar_one()
    if found != len(ids):
        raise Problem(422, "invalid_source", "A source does not exist or cannot be used for this question.")


async def all_allow_public(db: AsyncSession, ids: set[uuid.UUID]) -> bool:
    """The same test as `rights.source_allows_public` in the database, so the publish check and the public read
    filter can never disagree."""
    if not ids:
        return False
    allowed = (
        await db.execute(
            select(func.count()).where(QuestionSource.id.in_(ids), func.rights.source_allows_public(QuestionSource.id))
        )
    ).scalar_one()
    return bool(allowed == len(ids))
