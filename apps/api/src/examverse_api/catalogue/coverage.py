"""Coverage status of a paper (spec E2), computed only from verified records.

The counts come from SQL over the question bank in the coverage recompute (M2 step 4): `verified` counts questions
with `verification_status = 'VERIFIED'` only, never AI suggestions or unreviewed extractions. A paper is VERIFIED
only when the expected question count is known and every expected question is verified (the same rule is a CHECK on
`catalogue.exam_coverage`). Nothing here estimates or rounds coverage up.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class CoverageStatus(StrEnum):
    NOT_AVAILABLE = "NOT_AVAILABLE"
    NOT_YET_IMPORTED = "NOT_YET_IMPORTED"
    EXTRACTION_FAILED = "EXTRACTION_FAILED"
    UNDER_REVIEW = "UNDER_REVIEW"
    PARTIALLY_AVAILABLE = "PARTIALLY_AVAILABLE"
    VERIFIED = "VERIFIED"


@dataclass(frozen=True)
class CoverageCounts:
    expected: int | None
    extracted: int
    verified: int
    marked_not_available: bool = False  # staff recorded that no usable official paper exists
    extraction_failed: bool = False  # set by ingestion (M3) when the last extraction of this paper failed


def coverage_status(c: CoverageCounts) -> CoverageStatus:
    if c.verified < 0 or c.extracted < 0 or (c.expected is not None and c.expected <= 0):
        raise ValueError("counts must not be negative and expected must be positive")
    if c.expected is not None and c.verified > c.expected:
        raise ValueError("more verified questions than the paper has: fix the paper's expected count first")
    if c.expected is not None and c.verified == c.expected:
        return CoverageStatus.VERIFIED
    if c.verified > 0:
        return CoverageStatus.PARTIALLY_AVAILABLE
    if c.extracted > 0:
        return CoverageStatus.UNDER_REVIEW
    if c.extraction_failed:
        return CoverageStatus.EXTRACTION_FAILED
    if c.marked_not_available:
        return CoverageStatus.NOT_AVAILABLE
    return CoverageStatus.NOT_YET_IMPORTED
