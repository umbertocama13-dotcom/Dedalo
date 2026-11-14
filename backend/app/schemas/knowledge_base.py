from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Same limits as the diagnostics table columns.
MAX_SYMPTOM_LENGTH = 500
MAX_COMPONENT_LENGTH = 150
# TEXT columns hold 65,535 bytes; utf8mb4 uses up to 4 bytes per character.
MAX_TEXT_LENGTH = 10_000


class DiagnosticIn(BaseModel):
    """Fields an expert provides to create or replace a diagnostic.

    family_id and cycle_phase_id set the scope: both empty = every family,
    family only = whole family, family and phase = that phase only.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    symptom_description: str = Field(min_length=1, max_length=MAX_SYMPTOM_LENGTH)
    affected_component: str = Field(min_length=1, max_length=MAX_COMPONENT_LENGTH)
    probable_cause: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    recommended_solution: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    family_id: int | None = Field(default=None, gt=0)
    cycle_phase_id: int | None = Field(default=None, gt=0)
    # Optional link to a registered component; affected_component stays the text shown.
    component_id: int | None = Field(default=None, gt=0)
    # Chosen by the expert in the confirmation dialog. "validated" by default, so clients
    # written before validation existed keep creating diagnostics visible in the chat.
    validation_status: Literal["draft", "validated"] = "validated"

    @model_validator(mode="after")
    def _phase_requires_family(self) -> Self:
        """Rejects a phase without its family, mirroring the database CHECK constraint."""
        if self.cycle_phase_id is not None and self.family_id is None:
            raise ValueError("cycle_phase_id requires family_id: a phase always belongs to a family")
        return self


class DiagnosticOut(BaseModel):
    """A diagnostic as stored in the knowledge base, with family and phase names."""

    id: int
    symptom_description: str
    affected_component: str
    probable_cause: str
    recommended_solution: str
    family_id: int | None
    family_name: str | None
    cycle_phase_id: int | None
    phase_number: int | None
    phase_name: str | None
    component_id: int | None = None
    component_code: str | None = None
    component_name: str | None = None
    validation_status: Literal["draft", "validated"] = "validated"
    created_by: int
    created_at: datetime
    updated_by: int | None = None
    updated_at: datetime


class HistoryEntryOut(BaseModel):
    """The state of a diagnostic after one change (before it, for a delete)."""

    id: int
    diagnostic_id: int
    operation: Literal["create", "update", "validate", "import", "delete"]
    changed_by: int | None
    changed_by_username: str | None
    changed_at: datetime
    symptom_description: str
    affected_component: str
    probable_cause: str
    recommended_solution: str
    family_id: int | None
    cycle_phase_id: int | None
    component_id: int | None
    validation_status: Literal["draft", "validated"]


class ImportRowError(BaseModel):
    """A problem in an imported CSV file; the message is in Italian for the expert."""

    line: int
    column: str | None
    message: str


class ImportRowWarning(BaseModel):
    """A symptom of the file very similar, but not equal, to another one: it does not block the import."""

    line: int
    symptom: str
    similar_to: str
    source: str
    similarity: float


class ImportReport(BaseModel):
    """Outcome of a CSV import, both for the preview and for the real import."""

    applied: bool
    to_create: int
    to_update: int
    unchanged: int
    errors: list[ImportRowError]
    warnings: list[ImportRowWarning] = []
