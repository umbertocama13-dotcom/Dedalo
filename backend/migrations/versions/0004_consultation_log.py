"""Consultation log: diagnosis_sessions, diagnosis_turns and usage_counters.

Revision ID: 0004_consultation_log
Revises: 0003_assets

A session is one chat conversation (identified by the conversation_id the client
generates); each request to /diagnosis adds a turn. Sessions stay until an expert
analyses and deletes them. Before a session is deleted it is folded into
usage_counters, which is never deleted: usage indicators survive the cleanup.

usage_counters has one row per combination of its dimensions. Missing optional values
are stored as 0 (ids) or 'none' (texts) instead of NULL: a UNIQUE key treats two NULLs
as different on MySQL and SQLite, and the upsert that increments the counter needs it to
find the existing row. For the same reason the dimension columns have no foreign keys.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0004_consultation_log"
down_revision: str | None = "0003_assets"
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
    """Creates the three tables of the consultation log."""
    op.create_table(
        "diagnosis_sessions",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.String(36), nullable=False),
        # NULL when LOG_USER_ID=false (privacy option) or for a deleted user.
        sa.Column("user_id", ID, nullable=True),
        sa.Column("family_id", ID, nullable=True),
        sa.Column("cycle_phase_id", ID, nullable=True),
        sa.Column("station_asset_id", ID, nullable=True),
        sa.Column("machine_asset_id", ID, nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.Column("last_status", sa.String(12), nullable=False),
        sa.Column("last_confidence", sa.String(4), nullable=True),
        sa.Column("outcome", sa.String(12), nullable=False, server_default="open"),
        sa.Column("resolved_diagnostic_id", ID, nullable=True),
        sa.Column("outcome_note", sa.String(1000), nullable=True),
        sa.Column("outcome_updated_at", sa.DateTime(), nullable=True),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("conversation_id", name="uq_diagnosis_sessions_conversation"),
        sa.CheckConstraint(_in("outcome", OUTCOMES), name="chk_diagnosis_sessions_outcome"),
        sa.CheckConstraint(_in("last_status", STATUSES), name="chk_diagnosis_sessions_status"),
        sa.CheckConstraint(
            "last_confidence IS NULL OR " + _in("last_confidence", CONFIDENCES), name="chk_diagnosis_sessions_confidence"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_diagnosis_sessions_user", ondelete="SET NULL", onupdate="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["family_id"], ["product_families.id"], name="fk_diagnosis_sessions_family", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["cycle_phase_id"], ["cycle_phases.id"], name="fk_diagnosis_sessions_phase", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["station_asset_id"], ["assets.id"], name="fk_diagnosis_sessions_station", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["machine_asset_id"], ["assets.id"], name="fk_diagnosis_sessions_machine", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        # A deleted diagnosis must not block the log: the link is simply cleared.
        sa.ForeignKeyConstraint(
            ["resolved_diagnostic_id"],
            ["diagnostics.id"],
            name="fk_diagnosis_sessions_resolved",
            ondelete="SET NULL",
            onupdate="CASCADE",
        ),
        **TABLE_OPTIONS,
    )
    # Created one by one, in this order: indexes passed to create_table are kept in a set and
    # come out in a different order at every run. Explicit indexes on the foreign keys too:
    # MySQL would otherwise create them with its own names, and SQLite would scan the table
    # whenever a referenced row is deleted.
    for name, column in (
        ("idx_diagnosis_sessions_started", "started_at"),
        ("idx_diagnosis_sessions_user", "user_id"),
        ("idx_diagnosis_sessions_family", "family_id"),
        ("idx_diagnosis_sessions_phase", "cycle_phase_id"),
        ("idx_diagnosis_sessions_station", "station_asset_id"),
        ("idx_diagnosis_sessions_machine", "machine_asset_id"),
        ("idx_diagnosis_sessions_resolved", "resolved_diagnostic_id"),
    ):
        op.create_index(name, "diagnosis_sessions", [column])

    op.create_table(
        "diagnosis_turns",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("session_id", ID, nullable=False),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("operator_text", sa.String(1000), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("confidence", sa.String(4), nullable=True),
        sa.Column("mode", sa.String(13), nullable=False),
        sa.Column("ai_fallback", sa.Boolean(), nullable=False),
        # Ids, scores and probabilities of the hypotheses shown, as JSON text (portable on both backends).
        sa.Column("hypotheses_json", sa.Text(), nullable=False),
        sa.Column("unknown_probability", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.UniqueConstraint("session_id", "turn_index", name="uq_diagnosis_turns_session_index"),
        sa.ForeignKeyConstraint(
            ["session_id"], ["diagnosis_sessions.id"], name="fk_diagnosis_turns_session", ondelete="CASCADE", onupdate="CASCADE"
        ),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "usage_counters",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("stat_date", sa.Date(), nullable=False),
        sa.Column("family_id", ID, nullable=False, server_default="0"),
        sa.Column("cycle_phase_id", ID, nullable=False, server_default="0"),
        sa.Column("line_asset_id", ID, nullable=False, server_default="0"),
        sa.Column("station_asset_id", ID, nullable=False, server_default="0"),
        sa.Column("outcome", sa.String(12), nullable=False),
        sa.Column("last_status", sa.String(12), nullable=False),
        sa.Column("last_confidence", sa.String(4), nullable=False, server_default="none"),
        sa.Column("resolved_diagnostic_id", ID, nullable=False, server_default="0"),
        sa.Column("session_count", sa.Integer(), nullable=False),
        sa.UniqueConstraint(
            "stat_date",
            "family_id",
            "cycle_phase_id",
            "line_asset_id",
            "station_asset_id",
            "outcome",
            "last_status",
            "last_confidence",
            "resolved_diagnostic_id",
            name="uq_usage_counters_dimensions",
        ),
        **TABLE_OPTIONS,
    )


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")
