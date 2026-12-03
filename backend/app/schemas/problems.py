"""Input/output models of the knowledge base: problems with causes, solutions and flags."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Same limits as the columns: description VARCHAR(500); causes and solutions TEXT, which holds
# 65,535 bytes, i.e. at least 16,383 characters in utf8mb4 (up to 4 bytes per character).
MAX_PROBLEM_LENGTH = 500
MAX_TEXT_LENGTH = 10_000
# Far above any real problem; keeps a malformed request from writing thousands of rows.
MAX_CAUSES = 30
MAX_SOLUTIONS = 30
MAX_FLAGS = 1000

ValidationStatus = Literal["draft", "validated"]


class _Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class SolutionIn(_Input):
    description: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)


class CauseIn(_Input):
    """A possible cause with at least one solution; their number is their order in the lists."""

    description: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    solutions: list[SolutionIn] = Field(min_length=1, max_length=MAX_SOLUTIONS)


class ProblemIn(_Input):
    """A whole problem, as the expert enters it: the problem, its causes, their solutions, the flags.

    Empty flag lists mean "no restriction": every line, every component of the flagged lines,
    every model. A component can be flagged only together with its line.
    """

    description: str = Field(min_length=1, max_length=MAX_PROBLEM_LENGTH)
    causes: list[CauseIn] = Field(min_length=1, max_length=MAX_CAUSES)
    line_ids: list[int] = Field(default_factory=list, max_length=MAX_FLAGS)
    component_ids: list[int] = Field(default_factory=list, max_length=MAX_FLAGS)
    model_ids: list[int] = Field(default_factory=list, max_length=MAX_FLAGS)
    variant_ids: list[int] = Field(default_factory=list, max_length=MAX_FLAGS)
    # Chosen by the expert when saving; a draft is never proposed in the chat.
    validation_status: ValidationStatus = "draft"

    @field_validator("line_ids", "component_ids", "model_ids", "variant_ids")
    @classmethod
    def _unique_ids(cls, value: list[int]) -> list[int]:
        """Removes repeated ids, keeping the order: an element is either flagged or not."""
        return list(dict.fromkeys(value))


class SolutionOut(BaseModel):
    position: int
    description: str


class CauseOut(BaseModel):
    position: int
    description: str
    solutions: list[SolutionOut]


class ProblemContent(BaseModel):
    """What a problem says: texts and flags. Also the snapshot stored in the history."""

    description: str
    validation_status: ValidationStatus
    causes: list[CauseOut]
    line_ids: list[int]
    component_ids: list[int]
    model_ids: list[int]
    variant_ids: list[int]


class ProblemOut(ProblemContent):
    """A stored problem."""

    id: int
    created_by: int
    created_at: datetime
    updated_by: int | None
    updated_at: datetime


class ProblemHistoryOut(BaseModel):
    """The state of a problem after one change (before it, for a delete)."""

    id: int
    problem_id: int
    operation: Literal["create", "update", "validate", "import", "delete"]
    changed_by: int | None
    changed_by_username: str | None
    changed_at: datetime
    snapshot: ProblemContent
