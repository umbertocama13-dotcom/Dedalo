"""Output models of the report (usage indicators)."""

from pydantic import BaseModel


class OutcomeShare(BaseModel):
    """How many consultations ended with an outcome, and their share of the total (%)."""

    outcome: str
    sessions: int
    percentage: float


class DiagnosticUsage(BaseModel):
    """A diagnosis indicated as the solution, with how many times."""

    diagnostic_id: int
    symptom_description: str | None
    affected_component: str | None
    times_resolved: int


class NeverUsedDiagnostic(BaseModel):
    """A validated diagnosis never indicated as the solution."""

    id: int
    symptom_description: str
    affected_component: str


class UsageReport(BaseModel):
    """Usage indicators: deleted sessions (counters) plus sessions still in the log."""

    consultations: int
    outcomes: list[OutcomeShare]
    no_match: int
    no_match_percentage: float
    most_used: list[DiagnosticUsage]
    never_used: list[NeverUsedDiagnostic]
