"""Consultation log of the 3.0 chat: chat_sessions, chat_turns and chat_usage_counters.

Revision ID: 0008_chat_log
Revises: 0007_registry_problems

Same design as the 2.x log (0004): a session per conversation, a turn per request, and
counters that keep the usage after a session is deleted. The context is now line,
component, model and variant, and a resolved session says which **problem**, which **cause**
(its number) and which **solution** (its number) solved it: the resolved causes give the
order in which causes are shown.

New tables next to the 2.x ones ("expand, then contract", see 0007): the old chat keeps
working until the interface moves to the new one; a final revision drops the old tables.

No CHECK ties the cause number to the problem: MySQL forbids a CHECK on a column whose
foreign key has a referential action (error 3823), and resolved_problem_id becomes NULL when
the problem is deleted. The service checks the numbers when the outcome is given.

chat_usage_counters stores missing values as 0 / 'none' instead of NULL and has no foreign
keys, for the reasons explained in 0004 (UNIQUE key of the upsert, counters never deleted).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0008_chat_log"
down_revision: str | None = "0007_registry_problems"
branch_labels: str | None = None
depends_on: str | None = None

ID = sa.Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql")
TABLE_OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
    "sqlite_autoincrement": True,
}
NOW = sa.text("CURRENT_TIMESTAMP")
OUTCOMES = ("open", "resolved", "not_resolved", "escalated")
STATUSES = ("hypotheses", "no_match")
CONFIDENCES = ("high", "low")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    """Creates the three tables of the new consultation log."""
    op.create_table(
        "chat_sessions",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.String(36), nullable=False),
        # NULL when LOG_USER_ID=false (privacy option) or for a deleted user.
        sa.Column("user_id", ID, nullable=True),
        sa.Column("line_id", ID, nullable=False),
        sa.Column("component_id", ID, nullable=True),
        sa.Column("model_id", ID, nullable=True),
        sa.Column("variant_id", ID, nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.Column("last_status", sa.String(12), nullable=False),
        sa.Column("last_confidence", sa.String(4), nullable=True),
        sa.Column("outcome", sa.String(12), nullable=False, server_default="open"),
        sa.Column("resolved_problem_id", ID, nullable=True),
        sa.Column("resolved_cause_position", sa.Integer(), nullable=True),
        sa.Column("resolved_solution_position", sa.Integer(), nullable=True),
        sa.Column("outcome_note", sa.String(1000), nullable=True),
        sa.Column("outcome_updated_at", sa.DateTime(), nullable=True),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("conversation_id", name="uq_chat_sessions_conversation"),
        sa.CheckConstraint(_in("outcome", OUTCOMES), name="chk_chat_sessions_outcome"),
        sa.CheckConstraint(_in("last_status", STATUSES), name="chk_chat_sessions_status"),
        sa.CheckConstraint(
            "last_confidence IS NULL OR " + _in("last_confidence", CONFIDENCES), name="chk_chat_sessions_confidence"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_chat_sessions_user", ondelete="SET NULL", onupdate="CASCADE"),
        sa.ForeignKeyConstraint(
            ["line_id"], ["production_lines.id"], name="fk_chat_sessions_line", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["component_id"], ["components.id"], name="fk_chat_sessions_component", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["model_id"], ["product_models.id"], name="fk_chat_sessions_model", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"], ["model_variants.id"], name="fk_chat_sessions_variant", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        # A deleted problem must not block the log: the link is simply cleared.
        sa.ForeignKeyConstraint(
            ["resolved_problem_id"], ["problems.id"], name="fk_chat_sessions_resolved", ondelete="SET NULL", onupdate="CASCADE"
        ),
        **TABLE_OPTIONS,
    )
    # One by one, in this order: indexes passed to create_table come out in a random order (see 0004).
    for name, column in (
        ("idx_chat_sessions_started", "started_at"),
        ("idx_chat_sessions_user", "user_id"),
        ("idx_chat_sessions_line", "line_id"),
        ("idx_chat_sessions_component", "component_id"),
        ("idx_chat_sessions_model", "model_id"),
        ("idx_chat_sessions_variant", "variant_id"),
        ("idx_chat_sessions_resolved", "resolved_problem_id"),
    ):
        op.create_index(name, "chat_sessions", [column])

    op.create_table(
        "chat_turns",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("session_id", ID, nullable=False),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("operator_text", sa.String(1000), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("confidence", sa.String(4), nullable=True),
        sa.Column("mode", sa.String(13), nullable=False),
        sa.Column("ai_fallback", sa.Boolean(), nullable=False),
        # Ids, scores and probabilities of the problems shown, as JSON text (portable on both backends).
        sa.Column("hypotheses_json", sa.Text(), nullable=False),
        sa.Column("unknown_probability", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.UniqueConstraint("session_id", "turn_index", name="uq_chat_turns_session_index"),
        sa.ForeignKeyConstraint(
            ["session_id"], ["chat_sessions.id"], name="fk_chat_turns_session", ondelete="CASCADE", onupdate="CASCADE"
        ),
        **TABLE_OPTIONS,
    )

    dimensions = (
        "stat_date",
        "line_id",
        "component_id",
        "model_id",
        "variant_id",
        "outcome",
        "last_status",
        "last_confidence",
        "resolved_problem_id",
        "resolved_cause_position",
        "resolved_solution_position",
    )
    op.create_table(
        "chat_usage_counters",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("stat_date", sa.Date(), nullable=False),
        sa.Column("line_id", ID, nullable=False, server_default="0"),
        sa.Column("component_id", ID, nullable=False, server_default="0"),
        sa.Column("model_id", ID, nullable=False, server_default="0"),
        sa.Column("variant_id", ID, nullable=False, server_default="0"),
        sa.Column("outcome", sa.String(12), nullable=False),
        sa.Column("last_status", sa.String(12), nullable=False),
        sa.Column("last_confidence", sa.String(4), nullable=False, server_default="none"),
        sa.Column("resolved_problem_id", ID, nullable=False, server_default="0"),
        sa.Column("resolved_cause_position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("resolved_solution_position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("session_count", sa.Integer(), nullable=False),
        sa.UniqueConstraint(*dimensions, name="uq_chat_usage_counters_dimensions"),
        **TABLE_OPTIONS,
    )


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")
