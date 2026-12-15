"""Marking rules. Values come only from data (`exam_patterns.official_marking_scheme`, later
`mock_tests.marking_scheme`); nothing here encodes any exam's scheme.

    {"schema_version": 1,
     "default": {"correct": "4", "wrong": "-1"},
     "by_type": {"NAT": {"correct": "4", "wrong": "0"}},
     "sections": {"PHY": {"by_type": {"MSQ": {"correct": "4", "wrong": "-2",
                                               "partial": {"mode": "PER_CORRECT_IF_NO_WRONG", "per_option": "1"}}}}}}

Precedence: section + type, section default, type, scheme default.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from examverse_api.questions.types import DecimalStr, QuestionType

MARKING_SCHEMA_VERSION = 1


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PartialRule(_Model):
    """How a partly right answer to a multi-part question (MSQ, MATCH, MATRIX_MATCH, FILL_BLANK) is marked.

    - NONE: all or nothing.
    - PER_CORRECT_IF_NO_WRONG: any wrong part scores `wrong`; otherwise each right part earns `per_option` if given,
      else `correct` times the share of right parts.
    - PROPORTIONAL: `correct` times max(0, right parts - wrong parts) / parts in the key.
    """

    mode: Literal["NONE", "PER_CORRECT_IF_NO_WRONG", "PROPORTIONAL"] = "NONE"
    per_option: DecimalStr | None = None

    @model_validator(mode="after")
    def _per_option_only_when_used(self) -> PartialRule:
        if self.per_option is not None and self.mode != "PER_CORRECT_IF_NO_WRONG":
            raise ValueError("per_option applies only to PER_CORRECT_IF_NO_WRONG")
        if self.per_option is not None and Decimal(self.per_option) <= 0:
            raise ValueError("per_option must be positive")
        return self


class MarkingRule(_Model):
    correct: DecimalStr
    wrong: DecimalStr = "0"
    unattempted: DecimalStr = "0"
    partial: PartialRule = PartialRule()

    @model_validator(mode="after")
    def _signs(self) -> MarkingRule:
        if Decimal(self.correct) <= 0:
            raise ValueError("correct must be positive")
        if Decimal(self.wrong) > 0 or Decimal(self.unattempted) > 0:
            raise ValueError("wrong and unattempted must not add marks")
        return self


class SectionRules(_Model):
    default: MarkingRule | None = None
    by_type: dict[QuestionType, MarkingRule] = Field(default_factory=dict)


class MarkingScheme(_Model):
    schema_version: Literal[1]
    default: MarkingRule
    by_type: dict[QuestionType, MarkingRule] = Field(default_factory=dict)
    sections: dict[Annotated[str, Field(pattern=r"^[A-Z0-9_-]{1,20}$")], SectionRules] = Field(default_factory=dict)

    def rule_for(self, question_type: QuestionType, section_code: str | None = None) -> MarkingRule:
        section = self.sections.get(section_code) if section_code else None
        if section is not None:
            if question_type in section.by_type:
                return section.by_type[question_type]
            if section.default is not None:
                return section.default
        return self.by_type.get(question_type, self.default)
