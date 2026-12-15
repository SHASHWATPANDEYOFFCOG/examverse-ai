"""Question definitions, answer keys and student responses for every question type (DATABASE_DESIGN §4.1).

Three discriminated unions share the `type` tag with `questions.question_type`:
- `AnswerSpec` (stored in `question_versions.answer_spec`): what the question asks for.
- `AnswerKey` (stored in `question_answers.answer_value`): the authoritative key; never sent with the question.
- `Response` (student input in practice now, `attempt_responses` in M6).

Options are referred to by their label within a version ('A', 'B', ...; match columns by label within side), which is
stable across re-imports where generated option ids are not. Numbers are Decimal strings, never floats.
Pure data: no I/O, safe to import from the exam path.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

SCHEMA_VERSION = 1


class QuestionType(StrEnum):
    MCQ = "MCQ"
    MSQ = "MSQ"
    NAT = "NAT"
    ASSERTION_REASON = "ASSERTION_REASON"
    MATCH = "MATCH"
    MATRIX_MATCH = "MATRIX_MATCH"
    PASSAGE_SET_ITEM = "PASSAGE_SET_ITEM"
    CASE_STUDY_ITEM = "CASE_STUDY_ITEM"
    FILL_BLANK = "FILL_BLANK"
    TRUE_FALSE = "TRUE_FALSE"
    DESCRIPTIVE = "DESCRIPTIVE"
    CODING = "CODING"


CONTAINER_TYPES = frozenset({QuestionType.PASSAGE_SET_ITEM, QuestionType.CASE_STUDY_ITEM})
# Never auto-scored: a reviewer or rubric decides (ADR-022), and code is not executed (ADR-021).
MANUAL_TYPES = frozenset({QuestionType.DESCRIPTIVE})


def _decimal(value: str) -> str:
    try:
        d = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("not a number") from exc
    if not d.is_finite():
        raise ValueError("not a finite number")
    return value


def _unique(values: list[str]) -> list[str]:
    if len(set(values)) != len(values):
        raise ValueError("values must be unique")
    return values


Label = Annotated[str, Field(pattern=r"^[A-Za-z0-9]{1,10}$")]
DecimalStr = Annotated[str, Field(min_length=1, max_length=40), AfterValidator(_decimal)]
Labels = Annotated[list[Label], Field(min_length=2, max_length=10), AfterValidator(_unique)]
BlankId = Annotated[str, Field(pattern=r"^[a-z0-9_]{1,20}$")]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------------------------------------------------------
# Answer specs
# ---------------------------------------------------------------------------------------------------------------


class McqSpec(_Model):
    type: Literal[QuestionType.MCQ]
    option_labels: Labels


class AssertionReasonSpec(_Model):
    type: Literal[QuestionType.ASSERTION_REASON]
    option_labels: Labels


class MsqSpec(_Model):
    type: Literal[QuestionType.MSQ]
    option_labels: Labels
    min_select: int | None = Field(default=None, ge=1)
    max_select: int | None = Field(default=None, ge=1)


class NatSpec(_Model):
    type: Literal[QuestionType.NAT]
    value_kind: Literal["INTEGER", "DECIMAL"]
    unit: str | None = Field(default=None, max_length=20)
    decimals: int | None = Field(default=None, ge=0, le=6)


class MatchSpec(_Model):
    type: Literal[QuestionType.MATCH]
    left_labels: Labels
    right_labels: Labels
    one_to_one: bool


class MatrixMatchSpec(_Model):
    type: Literal[QuestionType.MATRIX_MATCH]
    row_labels: Labels
    col_labels: Labels


class Blank(_Model):
    id: BlankId
    kind: Literal["TEXT", "NUMBER"]


class FillBlankSpec(_Model):
    type: Literal[QuestionType.FILL_BLANK]
    blanks: list[Blank] = Field(min_length=1, max_length=20)


class TrueFalseSpec(_Model):
    type: Literal[QuestionType.TRUE_FALSE]


class DescriptiveSpec(_Model):
    type: Literal[QuestionType.DESCRIPTIVE]
    word_limit: int | None = Field(default=None, ge=1, le=10000)


class CodingSpec(_Model):
    """Stored and rendered only (owner decision Q6). CHOICE mode is auto-scored like an MCQ; OUTPUT mode compares the
    stated output text, because no code is ever executed."""

    type: Literal[QuestionType.CODING]
    mode: Literal["CHOICE", "OUTPUT"]
    language_options: list[Annotated[str, Field(pattern=r"^[a-z0-9+#]{1,20}$")]] = Field(default_factory=list)
    starter_code: str | None = Field(default=None, max_length=20000)
    option_labels: list[Label] | None = None


InnerSpec = Annotated[
    McqSpec
    | AssertionReasonSpec
    | MsqSpec
    | NatSpec
    | MatchSpec
    | MatrixMatchSpec
    | FillBlankSpec
    | TrueFalseSpec
    | DescriptiveSpec
    | CodingSpec,
    Field(discriminator="type"),
]


class PassageItemSpec(_Model):
    type: Literal[QuestionType.PASSAGE_SET_ITEM]
    inner: InnerSpec


class CaseStudyItemSpec(_Model):
    type: Literal[QuestionType.CASE_STUDY_ITEM]
    inner: InnerSpec


AnswerSpec = Annotated[
    McqSpec
    | AssertionReasonSpec
    | MsqSpec
    | NatSpec
    | MatchSpec
    | MatrixMatchSpec
    | FillBlankSpec
    | TrueFalseSpec
    | DescriptiveSpec
    | CodingSpec
    | PassageItemSpec
    | CaseStudyItemSpec,
    Field(discriminator="type"),
]

# ---------------------------------------------------------------------------------------------------------------
# Answer keys
# ---------------------------------------------------------------------------------------------------------------


class ExactRule(_Model):
    kind: Literal["EXACT"]
    value: DecimalStr


class RangeRule(_Model):
    kind: Literal["RANGE"]
    min: DecimalStr
    max: DecimalStr


class AbsTolRule(_Model):
    kind: Literal["ABS_TOL"]
    value: DecimalStr
    tol: DecimalStr


class RelTolRule(_Model):
    kind: Literal["REL_TOL"]
    value: DecimalStr
    tol: DecimalStr


NumericRule = Annotated[ExactRule | RangeRule | AbsTolRule | RelTolRule, Field(discriminator="kind")]
NumericRules = Annotated[list[NumericRule], Field(min_length=1, max_length=10)]


class McqKey(_Model):
    type: Literal[QuestionType.MCQ]
    # More than one only when the authority accepted several options for the same question.
    correct: Annotated[list[Label], Field(min_length=1, max_length=10), AfterValidator(_unique)]


class AssertionReasonKey(_Model):
    type: Literal[QuestionType.ASSERTION_REASON]
    correct: Annotated[list[Label], Field(min_length=1, max_length=10), AfterValidator(_unique)]


class MsqKey(_Model):
    type: Literal[QuestionType.MSQ]
    correct: Annotated[list[Label], Field(min_length=1, max_length=10), AfterValidator(_unique)]


class NatKey(_Model):
    type: Literal[QuestionType.NAT]
    accepted: NumericRules


class MatchKey(_Model):
    type: Literal[QuestionType.MATCH]
    pairs: dict[Label, Annotated[list[Label], Field(min_length=1), AfterValidator(_unique)]] = Field(min_length=1)


class MatrixMatchKey(_Model):
    type: Literal[QuestionType.MATRIX_MATCH]
    cells: dict[Label, Annotated[list[Label], AfterValidator(_unique)]] = Field(min_length=1)


class TextBlankKey(_Model):
    kind: Literal["TEXT"]
    accepted: Annotated[list[Annotated[str, Field(min_length=1, max_length=200)]], Field(min_length=1, max_length=20)]
    case_sensitive: bool = False


class NumberBlankKey(_Model):
    kind: Literal["NUMBER"]
    accepted: NumericRules


BlankKey = Annotated[TextBlankKey | NumberBlankKey, Field(discriminator="kind")]


class FillBlankKey(_Model):
    type: Literal[QuestionType.FILL_BLANK]
    blanks: dict[BlankId, BlankKey] = Field(min_length=1)


class TrueFalseKey(_Model):
    type: Literal[QuestionType.TRUE_FALSE]
    value: bool


class DescriptiveKey(_Model):
    type: Literal[QuestionType.DESCRIPTIVE]
    model_answer_md: str | None = Field(default=None, max_length=20000)


class CodingKey(_Model):
    type: Literal[QuestionType.CODING]
    correct: list[Label] | None = None  # CHOICE mode
    expected_output: str | None = Field(default=None, max_length=5000)  # OUTPUT mode


InnerKey = Annotated[
    McqKey
    | AssertionReasonKey
    | MsqKey
    | NatKey
    | MatchKey
    | MatrixMatchKey
    | FillBlankKey
    | TrueFalseKey
    | DescriptiveKey
    | CodingKey,
    Field(discriminator="type"),
]


class PassageItemKey(_Model):
    type: Literal[QuestionType.PASSAGE_SET_ITEM]
    inner: InnerKey


class CaseStudyItemKey(_Model):
    type: Literal[QuestionType.CASE_STUDY_ITEM]
    inner: InnerKey


AnswerKey = Annotated[
    McqKey
    | AssertionReasonKey
    | MsqKey
    | NatKey
    | MatchKey
    | MatrixMatchKey
    | FillBlankKey
    | TrueFalseKey
    | DescriptiveKey
    | CodingKey
    | PassageItemKey
    | CaseStudyItemKey,
    Field(discriminator="type"),
]

# ---------------------------------------------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------------------------------------------


class McqResponse(_Model):
    type: Literal[QuestionType.MCQ]
    option: Label


class AssertionReasonResponse(_Model):
    type: Literal[QuestionType.ASSERTION_REASON]
    option: Label


class MsqResponse(_Model):
    type: Literal[QuestionType.MSQ]
    options: Annotated[list[Label], Field(min_length=1, max_length=10), AfterValidator(_unique)]


class NatResponse(_Model):
    type: Literal[QuestionType.NAT]
    value: Annotated[str, Field(min_length=1, max_length=40)]  # parsed at scoring; bad input scores as wrong


class MatchResponse(_Model):
    type: Literal[QuestionType.MATCH]
    pairs: dict[Label, Annotated[list[Label], AfterValidator(_unique)]] = Field(min_length=1)


class MatrixMatchResponse(_Model):
    type: Literal[QuestionType.MATRIX_MATCH]
    cells: dict[Label, Annotated[list[Label], AfterValidator(_unique)]] = Field(min_length=1)


class FillBlankResponse(_Model):
    type: Literal[QuestionType.FILL_BLANK]
    blanks: dict[BlankId, Annotated[str, Field(max_length=200)]] = Field(min_length=1)


class TrueFalseResponse(_Model):
    type: Literal[QuestionType.TRUE_FALSE]
    value: bool


class DescriptiveResponse(_Model):
    type: Literal[QuestionType.DESCRIPTIVE]
    text: Annotated[str, Field(min_length=1, max_length=50000)]


class CodingResponse(_Model):
    type: Literal[QuestionType.CODING]
    option: Label | None = None
    output: str | None = Field(default=None, max_length=5000)
    code: str | None = Field(default=None, max_length=50000)
    language: str | None = Field(default=None, max_length=20)


InnerResponse = Annotated[
    McqResponse
    | AssertionReasonResponse
    | MsqResponse
    | NatResponse
    | MatchResponse
    | MatrixMatchResponse
    | FillBlankResponse
    | TrueFalseResponse
    | DescriptiveResponse
    | CodingResponse,
    Field(discriminator="type"),
]


class PassageItemResponse(_Model):
    type: Literal[QuestionType.PASSAGE_SET_ITEM]
    inner: InnerResponse


class CaseStudyItemResponse(_Model):
    type: Literal[QuestionType.CASE_STUDY_ITEM]
    inner: InnerResponse


Response = Annotated[
    McqResponse
    | AssertionReasonResponse
    | MsqResponse
    | NatResponse
    | MatchResponse
    | MatrixMatchResponse
    | FillBlankResponse
    | TrueFalseResponse
    | DescriptiveResponse
    | CodingResponse
    | PassageItemResponse
    | CaseStudyItemResponse,
    Field(discriminator="type"),
]
