"""Baseline: the v2 schema exactly as the old schema.sql files created it.

Revision ID: 0001_baseline
Revises:

A database created by the old schema.sql (before Alembic) is not migrated through this
file: app/db_migrations.py recognises it and marks it as already being at this revision.
For that mark to be true, this migration must keep describing the v2 schema as it was,
including its differences between backends (users.role is an ENUM on MySQL and a
VARCHAR with an unnamed CHECK on SQLite). Do not edit it: changes go in a new revision.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None

# MySQL: unsigned ids. SQLite: plain INTEGER, required by INTEGER PRIMARY KEY AUTOINCREMENT.
ID = sa.Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql")

# MySQL compares these names ignoring case through the table collation (utf8mb4_unicode_ci);
# SQLite needs NOCASE on the column to do the same.
USERNAME = sa.String(50).with_variant(sa.String(50, collation="NOCASE"), "sqlite")
FAMILY_NAME = sa.String(100).with_variant(sa.String(100, collation="NOCASE"), "sqlite")

# sqlite_autoincrement: ids are never reused after a delete, as with MySQL's AUTO_INCREMENT.
TABLE_OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
    "sqlite_autoincrement": True,
}

NOW = sa.text("CURRENT_TIMESTAMP")


def upgrade() -> None:
    """Creates users, product_families, cycle_phases and diagnostics."""
    is_sqlite = op.get_context().dialect.name == "sqlite"

    op.create_table(
        "users",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("username", USERNAME, nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(10) if is_sqlite else mysql.ENUM("expert", "operator"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.UniqueConstraint("username", name="uq_users_username"),
        *([sa.CheckConstraint("role IN ('expert', 'operator')")] if is_sqlite else []),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "product_families",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("family_name", FAMILY_NAME, nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.UniqueConstraint("family_name", name="uq_product_families_name"),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "cycle_phases",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("family_id", ID, nullable=False),
        # SQLite has no unsigned types: the CHECK gives the same rule.
        sa.Column("phase_number", sa.SmallInteger() if is_sqlite else mysql.SMALLINT(unsigned=True), nullable=False),
        sa.Column("phase_name", sa.String(100), nullable=False),
        sa.UniqueConstraint("family_id", "phase_number", name="uq_cycle_phases_family_number"),
        # Logically redundant (id is already unique), but required as the target of the
        # composite FK in diagnostics that enforces phase/family coherence.
        sa.UniqueConstraint("id", "family_id", name="uq_cycle_phases_id_family"),
        sa.ForeignKeyConstraint(
            ["family_id"],
            ["product_families.id"],
            name="fk_cycle_phases_family",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        *([sa.CheckConstraint("phase_number >= 0")] if is_sqlite else []),
        **TABLE_OPTIONS,
    )

    # One row per diagnosis. The scope is given by two optional columns:
    #   family_id NULL                      -> valid for every family
    #   family_id set, cycle_phase_id NULL  -> valid for the whole family
    #   family_id set, cycle_phase_id set   -> valid only in that phase
    # No UNIQUE on symptom_description: the same symptom may have several alternative
    # causes/solutions, each stored as its own row.
    op.create_table(
        "diagnostics",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("symptom_description", sa.String(500), nullable=False),
        sa.Column("affected_component", sa.String(150), nullable=False),
        sa.Column("probable_cause", sa.Text(), nullable=False),
        sa.Column("recommended_solution", sa.Text(), nullable=False),
        sa.Column("family_id", ID, nullable=True),
        sa.Column("cycle_phase_id", ID, nullable=True),
        sa.Column("created_by", ID, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            # SQLite has no ON UPDATE clause: the repository sets updated_at in every UPDATE.
            server_default=NOW if is_sqlite else sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
        ),
        # A phase always belongs to a family, so a phase-scoped row must name the family too.
        sa.CheckConstraint(
            "cycle_phase_id IS NULL OR family_id IS NOT NULL",
            name="chk_diagnostics_phase_requires_family",
        ),
        # MySQL forbids CASCADE/SET NULL actions on columns used in a CHECK constraint
        # (error 3823), so both context FKs use RESTRICT.
        sa.ForeignKeyConstraint(
            ["family_id"],
            ["product_families.id"],
            name="fk_diagnostics_family",
            ondelete="RESTRICT",
            onupdate="RESTRICT",
        ),
        # Composite FK instead of a trigger: the (phase, family) pair must exist in
        # cycle_phases, so a phase can never be linked to a family it does not belong to.
        # Both backends skip the check when any column is NULL, which allows family-only rows.
        sa.ForeignKeyConstraint(
            ["cycle_phase_id", "family_id"],
            ["cycle_phases.id", "cycle_phases.family_id"],
            name="fk_diagnostics_phase_family",
            ondelete="RESTRICT",
            onupdate="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_diagnostics_created_by",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_diagnostics_context", "diagnostics", ["family_id", "cycle_phase_id"])
    op.create_index("idx_diagnostics_phase_family", "diagnostics", ["cycle_phase_id", "family_id"])
    op.create_index("idx_diagnostics_created_by", "diagnostics", ["created_by"])


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")
