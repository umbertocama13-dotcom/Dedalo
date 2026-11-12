"""users.role becomes VARCHAR(10) + a named CHECK on both backends; SQLite tables normalised.

Revision ID: 0002_unified_role
Revises: 0001_baseline

MySQL: the ENUM column is converted in place. Values, column order and foreign keys do
not change.

SQLite: the column was already a VARCHAR with a CHECK, but the CHECK had no name, like
the one on cycle_phases.phase_number. Alembic's batch mode (the only way to alter a
SQLite table: it recreates it) silently drops unnamed CHECKs, so both get a name here.
All four tables are recreated from the explicit definitions below, not only those two:
the DDL written by hand in the old schema.sql puts constraints on several lines, and
SQLAlchemy then cannot read back the names and the ON DELETE / ON UPDATE rules of the
foreign keys. After this revision the tables of a database created by the old schema.sql
and those of a new one are defined in the same way, written by SQLAlchemy, so later
revisions behave identically on both.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0002_unified_role"
down_revision: str | None = "0001_baseline"
branch_labels: str | None = None
depends_on: str | None = None

ROLE_CHECK = "role IN ('expert', 'operator')"


def upgrade() -> None:
    """Unifies users.role and, on SQLite, recreates the tables with named constraints."""
    if op.get_context().dialect.name == "sqlite":
        _rebuild_sqlite_tables()
        return
    # One statement instead of alter_column + create_check_constraint: MySQL cannot roll
    # back DDL, and this way the column is never left converted but without its CHECK.
    op.execute(f"ALTER TABLE users MODIFY role VARCHAR(10) NOT NULL, ADD CONSTRAINT chk_users_role CHECK ({ROLE_CHECK})")


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")


def _rebuild_sqlite_tables() -> None:
    """Recreates every table from its explicit definition, keeping its rows."""
    for table in _sqlite_tables():
        # copy_from: the table is built from this definition instead of being read back from
        # the database, which would lose AUTOINCREMENT, COLLATE NOCASE and the unnamed CHECKs.
        with op.batch_alter_table(table.name, copy_from=table, recreate="always"):
            pass


def _sqlite_tables() -> list[sa.Table]:
    """Defines the four tables as SQLite must store them after this revision.

    Returns:
        The tables; the order does not matter because foreign keys are off during migrations.
    """
    metadata = sa.MetaData()
    now = sa.text("CURRENT_TIMESTAMP")
    users = sa.Table(
        "users",
        metadata,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("username", sa.String(50, collation="NOCASE"), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=now),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sa.CheckConstraint(ROLE_CHECK, name="chk_users_role"),
        sqlite_autoincrement=True,
    )
    product_families = sa.Table(
        "product_families",
        metadata,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("family_name", sa.String(100, collation="NOCASE"), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.UniqueConstraint("family_name", name="uq_product_families_name"),
        sqlite_autoincrement=True,
    )
    cycle_phases = sa.Table(
        "cycle_phases",
        metadata,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("family_id", sa.Integer(), nullable=False),
        sa.Column("phase_number", sa.SmallInteger(), nullable=False),
        sa.Column("phase_name", sa.String(100), nullable=False),
        sa.UniqueConstraint("family_id", "phase_number", name="uq_cycle_phases_family_number"),
        sa.UniqueConstraint("id", "family_id", name="uq_cycle_phases_id_family"),
        sa.ForeignKeyConstraint(
            ["family_id"],
            ["product_families.id"],
            name="fk_cycle_phases_family",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        sa.CheckConstraint("phase_number >= 0", name="chk_cycle_phases_phase_number"),
        sqlite_autoincrement=True,
    )
    diagnostics = sa.Table(
        "diagnostics",
        metadata,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("symptom_description", sa.String(500), nullable=False),
        sa.Column("affected_component", sa.String(150), nullable=False),
        sa.Column("probable_cause", sa.Text(), nullable=False),
        sa.Column("recommended_solution", sa.Text(), nullable=False),
        sa.Column("family_id", sa.Integer(), nullable=True),
        sa.Column("cycle_phase_id", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=now),
        sa.CheckConstraint(
            "cycle_phase_id IS NULL OR family_id IS NOT NULL",
            name="chk_diagnostics_phase_requires_family",
        ),
        sa.ForeignKeyConstraint(
            ["family_id"],
            ["product_families.id"],
            name="fk_diagnostics_family",
            ondelete="RESTRICT",
            onupdate="RESTRICT",
        ),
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
        sa.Index("idx_diagnostics_context", "family_id", "cycle_phase_id"),
        sa.Index("idx_diagnostics_phase_family", "cycle_phase_id", "family_id"),
        sa.Index("idx_diagnostics_created_by", "created_by"),
        sqlite_autoincrement=True,
    )
    return [users, product_families, cycle_phases, diagnostics]
