"""Input/output models of the consultation log (sessions, turns, outcomes)."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Outcome = Literal["open", "resolved", "not_resolved", "escalated"]
MAX_NOTE_LENGTH = 1000


class OutcomeIn(BaseModel):
    """Outcome given by the operator; giving it again overwrites the previous one."""

    model_config = ConfigDict(str_strip_whitespace=True)

    outcome: Outcome
    resolved_diagnostic_id: int | None = Field(default=None, gt=0)
    note: str | None = Field(default=None, max_length=MAX_NOTE_LENGTH)

    @model_validator(mode="after")
    def _diagnostic_only_when_resolved(self) -> Self:
        """A solving diagnosis makes sense only for a resolved problem."""
        if self.resolved_diagnostic_id is not None and self.outcome != "resolved":
            raise ValueError("resolved_diagnostic_id is allowed only with outcome 'resolved'")
        return self


class TurnOut(BaseModel):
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


class SessionOut(BaseModel):
    """A logged conversation, with the names of its context."""

    conversation_id: str
    user_id: int | None
    username: str | None
    family_id: int | None
    family_name: str | None
    cycle_phase_id: int | None
    phase_number: int | None
    phase_name: str | None
    station_asset_id: int | None
    station_code: str | None
    station_name: str | None
    machine_asset_id: int | None
    machine_code: str | None
    machine_name: str | None
    started_at: datetime
    last_status: str
    last_confidence: str | None
    outcome: Outcome
    resolved_diagnostic_id: int | None
    outcome_note: str | None
    outcome_updated_at: datetime | None
    closed_at: datetime | None
    turns: list[TurnOut] = Field(default_factory=list)
