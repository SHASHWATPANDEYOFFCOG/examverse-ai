"""Guardian verification methods (spec J2, PRIVACY_AND_DPDP §5).

Production has no method until the owner and counsel choose one (PROGRESS Q5). While `verifier_for` returns None,
verification answers 503 and under-18 registration stays closed whatever the feature flag says.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from examverse_api.core.config import Settings
from examverse_api.identity.models import AgeBand, User


@dataclass(frozen=True)
class VerificationResult:
    passed: bool
    evidence_ref: str | None


class GuardianVerifier(Protocol):
    methods: tuple[str, ...]

    async def verify(self, guardian_user: User, method: str, evidence: str | None) -> VerificationResult: ...


class DevStubVerifier:
    """Development/test only. Passes for an adult account with a verified email. NOT an age-verification method."""

    methods: tuple[str, ...] = ("DEV_STUB",)

    async def verify(self, guardian_user: User, method: str, evidence: str | None) -> VerificationResult:
        ok = (
            method == "DEV_STUB"
            and guardian_user.age_band == AgeBand.ADULT
            and guardian_user.email_verified_at is not None
        )
        return VerificationResult(passed=ok, evidence_ref="dev-stub" if ok else None)


def verifier_for(settings: Settings) -> GuardianVerifier | None:
    return DevStubVerifier() if settings.is_dev_like else None


def guardian_verification_available(settings: Settings) -> bool:
    """Whether a minor's guardian could be verified here. Under-18 accounts are refused while this is False."""
    return verifier_for(settings) is not None
