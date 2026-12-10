"""Traceability and validation of diagnostics: updated_by, validation_status, diagnostics_history.

Revision ID: 0005_history_validation
Revises: 0004_consultation_log

* validation_status: 'draft' diagnostics are never proposed in the chat. Rows that
  already exist become 'validated' (they were visible in the chat until now).
* diagnostics_history: a copy of the row at every change (create, update, validate,
  import) and of its last state when it is deleted. diagnostic_id has no foreign key on
  purpose: the history of a deleted diagnostic must stay.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0005_history_validation"
down_revision: str | None = "0004_consultation_log"
branch_labels: str | None = None
depends_on: str | None = None

ID = sa.Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql")
TABLE_OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
    "sqlite_autoincrement": True,
}
STATUS_CHECK = "validation_status IN ('draft', 'validated')"
OPERATIONS = ("create", "update", "validate", "import", "delete")


def upgrade() -> None:
    """Adds the two columns to diagnostics and creates the history table."""
    # SQLite: batch mode recreates diagnostics; AUTOINCREMENT is not read back, so passed again.
    with op.batch_alter_table("diagnostics", table_kwargs={"sqlite_autoincrement": True}) as batch:
        batch.add_column(sa.Column("updated_by", ID, nullable=True))
        batch.add_column(sa.Column("validation_status", sa.String(10), nullable=False, server_default="validated"))
        batch.create_check_constraint("chk_diagnostics_validation_status", STATUS_CHECK)
        batch.create_foreign_key(
            "fk_diagnostics_updated_by", "users", ["updated_by"], ["id"], ondelete="RESTRICT", onupdate="CASCADE"
        )
        batch.create_index("idx_diagnostics_updated_by", ["updated_by"])

    op.create_table(
        "diagnostics_history",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("diagnostic_id", ID, nullable=False),
        sa.Column("operation", sa.String(10), nullable=False),
        sa.Column("changed_by", ID, nullable=True),
        sa.Column("changed_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("symptom_description", sa.String(500), nullable=False),
        sa.Column("affected_component", sa.String(150), nullable=False),
        sa.Column("probable_cause", sa.Text(), nullable=False),
        sa.Column("recommended_solution", sa.Text(), nullable=False),
        sa.Column("family_id", ID, nullable=True),
        sa.Column("cycle_phase_id", ID, nullable=True),
        sa.Column("component_id", ID, nullable=True),
        sa.Column("validation_status", sa.String(10), nullable=False),
        sa.CheckConstraint(
            "operation IN (" + ", ".join(f"'{name}'" for name in OPERATIONS) + ")", name="chk_diagnostics_history_operation"
        ),
        sa.ForeignKeyConstraint(
            ["changed_by"], ["users.id"], name="fk_diagnostics_history_user", ondelete="SET NULL", onupdate="CASCADE"
        ),
        **TABLE_OPTIONS,
    )
    # One by one: indexes passed to create_table come out in a random order (see 0004).
    op.create_index("idx_diagnostics_history_diagnostic", "diagnostics_history", ["diagnostic_id"])
    op.create_index("idx_diagnostics_history_user", "diagnostics_history", ["changed_by"])


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")
