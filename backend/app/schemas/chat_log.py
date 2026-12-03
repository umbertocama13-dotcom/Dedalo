"""Output models of the consultation log of the 3.0 chat (expert views) and of its report."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.chat import Outcome


class ChatTurnOut(BaseModel):
    """One request of the conversation and what Dedalo answered."""

    turn_index: int
    operator_text: str
    status: str
    confidence: str | None
    mode: str
    ai_fallback: bool
    hypotheses_json: str
    unknown_probability: int | None
    created_at: datetime


class ChatSessionOut(BaseModel):
    """A logged conversation, with the codes and names of its context."""

    conversation_id: str
    user_id: int | None
    username: str | None
    line_id: int
    line_code: str
    component_id: int | None
    component_code: str | None
    component_name: str | None
    model_id: int | None
    model_name: str | None
    variant_id: int | None
    variant_code: str | None
    started_at: datetime
    last_status: str
    last_confidence: str | None
    outcome: Outcome
    resolved_problem_id: int | None
    resolved_cause_position: int | None
    resolved_solution_position: int | None
    outcome_note: str | None
    outcome_updated_at: datetime | None
    closed_at: datetime | None
    turns: list[ChatTurnOut] = Field(default_factory=list)


class OutcomeShare(BaseModel):
    """How many consultations ended with an outcome, and their share of the total (%)."""

    outcome: str
    sessions: int
    percentage: float


class LineUsage(BaseModel):
    """Consultations of one line."""

    line_id: int
    line_code: str | None
    sessions: int
    resolved: int
    no_match: int


class SolutionUsage(BaseModel):
    position: int
    description: str | None
    times_resolved: int


class CauseUsage(BaseModel):
    """A cause indicated as the one that solved its problem; texts are None if it no longer exists."""

    position: int
    description: str | None
    times_resolved: int
    solutions: list[SolutionUsage]


class ProblemUsage(BaseModel):
    """A problem indicated as solved, with how many times, and which causes and solutions solved it."""

    problem_id: int
    description: str | None
    times_resolved: int
    causes: list[CauseUsage]


class NeverUsedProblem(BaseModel):
    """A validated problem never indicated as solved."""

    id: int
    description: str


class ChatUsageReport(BaseModel):
    """Usage indicators: deleted sessions (counters) plus sessions still in the log."""

    consultations: int
    outcomes: list[OutcomeShare]
    no_match: int
    no_match_percentage: float
    by_line: list[LineUsage]
    most_used: list[ProblemUsage]
    never_used: list[NeverUsedProblem]
