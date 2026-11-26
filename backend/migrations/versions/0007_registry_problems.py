"""New registry (lines > stations > components, models > variants) and problems with causes and solutions.

Revision ID: 0007_registry_problems
Revises: 0006_users_active

Dedalo 3.0 replaces families, phases, assets and diagnostics. The change is split in two
revisions ("expand, then contract"):

* this one only ADDS the new tables, next to the old ones, so the 2.x code keeps working
  while the new one is written and tested;
* 0008 will remove the old tables and recreate the consultation log.

The old ``components`` table (components of the 2.x machines) is renamed to
``legacy_components``, because the new registry needs the name. Both backends move the
foreign key of diagnostics.component_id to the new name by themselves.

Registry rules enforced here:

* line codes are unique; station and component codes are unique within their line
  (ST01 and R10 can exist on L01 and on L02);
* a component belongs to a station of its own line: composite FK (station_id, line_id),
  the same technique used for phases and families in the baseline;
* a component can be flagged on a problem only if its line is flagged too: composite FK
  (problem_id, line_id) on problem_lines. Removing the line flag removes its component flags.

Every table has a surrogate id, like the existing ones, also the flag tables: their
natural key is a UNIQUE constraint.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0007_registry_problems"
down_revision: str | None = "0006_users_active"
branch_labels: str | None = None
depends_on: str | None = None

ID = sa.Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql")
# Codes and model names are compared ignoring case: table collation on MySQL, NOCASE on SQLite.
CODE = sa.String(50).with_variant(sa.String(50, collation="NOCASE"), "sqlite")
MODEL_NAME = sa.String(150).with_variant(sa.String(150, collation="NOCASE"), "sqlite")
TABLE_OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
    "sqlite_autoincrement": True,
}
NOW = sa.text("CURRENT_TIMESTAMP")
STATUS_CHECK = "validation_status IN ('draft', 'validated')"
OPERATIONS = ("create", "update", "validate", "import", "delete")


def upgrade() -> None:
    """Renames the old components table and creates the registry and problem tables."""
    op.rename_table("components", "legacy_components")
    _create_registry()
    _create_problems()
    _copy_plant()


def _timestamps() -> list[sa.Column]:
    """Returns new created_at / updated_at columns (a Column object can belong to one table only)."""
    is_sqlite = op.get_context().dialect.name == "sqlite"
    # MySQL refreshes updated_at by itself; SQLite has no ON UPDATE, so the repository sets it.
    updated_at_default = NOW if is_sqlite else sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP")
    return [
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=updated_at_default),
    ]


def _active() -> sa.Column:
    """Returns a new is_active column: rows are deactivated, never deleted."""
    return sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1"))


def _create_registry() -> None:
    """Creates plant, lines, stations, components, models, variants and line_variants."""
    # One row only (the service never inserts a second one): the header of the knowledge base.
    op.create_table(
        "plant",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("code", CODE, nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        *_timestamps(),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "production_lines",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("code", CODE, nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        _active(),
        *_timestamps(),
        sa.UniqueConstraint("code", name="uq_production_lines_code"),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "stations",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("line_id", ID, nullable=False),
        sa.Column("code", CODE, nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        # Position in the flow of the line (the "ordine" of the registry).
        sa.Column("position", sa.Integer(), nullable=False),
        _active(),
        *_timestamps(),
        sa.UniqueConstraint("line_id", "code", name="uq_stations_line_code"),
        # Logically redundant (id is unique), but required as the target of the composite FK
        # of components, which keeps a component on a station of its own line.
        sa.UniqueConstraint("id", "line_id", name="uq_stations_id_line"),
        sa.CheckConstraint("position >= 0", name="chk_stations_position"),
        sa.ForeignKeyConstraint(["line_id"], ["production_lines.id"], name="fk_stations_line", ondelete="RESTRICT", onupdate="RESTRICT"),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "components",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("line_id", ID, nullable=False),
        sa.Column("station_id", ID, nullable=False),
        sa.Column("code", CODE, nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("component_type", sa.String(50), nullable=True),
        # Maker and model (e.g. "Fanuc M-20iD"): recognizes the same machine on other lines.
        sa.Column("manufacturer_model", sa.String(150), nullable=True),
        _active(),
        *_timestamps(),
        sa.UniqueConstraint("line_id", "code", name="uq_components_line_code"),
        # Target of the composite FK of problem_components (see the module docstring).
        sa.UniqueConstraint("id", "line_id", name="uq_components_id_line"),
        sa.ForeignKeyConstraint(
            ["station_id", "line_id"],
            ["stations.id", "stations.line_id"],
            name="fk_components_station",
            ondelete="RESTRICT",
            onupdate="RESTRICT",
        ),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_components_station_line", "components", ["station_id", "line_id"])

    op.create_table(
        "product_models",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("name", MODEL_NAME, nullable=False),
        _active(),
        *_timestamps(),
        sa.UniqueConstraint("name", name="uq_product_models_name"),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "model_variants",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("model_id", ID, nullable=False),
        sa.Column("code", CODE, nullable=False),
        _active(),
        *_timestamps(),
        sa.UniqueConstraint("code", name="uq_model_variants_code"),
        sa.ForeignKeyConstraint(
            ["model_id"], ["product_models.id"], name="fk_model_variants_model", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_model_variants_model", "model_variants", ["model_id"])

    # Which variants are processed on which line.
    op.create_table(
        "line_variants",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("line_id", ID, nullable=False),
        sa.Column("variant_id", ID, nullable=False),
        sa.UniqueConstraint("line_id", "variant_id", name="uq_line_variants_line_variant"),
        sa.ForeignKeyConstraint(["line_id"], ["production_lines.id"], name="fk_line_variants_line", ondelete="RESTRICT", onupdate="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["variant_id"], ["model_variants.id"], name="fk_line_variants_variant", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_line_variants_variant", "line_variants", ["variant_id"])


def _create_problems() -> None:
    """Creates problems, causes, solutions, the four flag tables and the history."""
    op.create_table(
        "problems",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("validation_status", sa.String(10), nullable=False, server_default="draft"),
        sa.Column("created_by", ID, nullable=False),
        sa.Column("updated_by", ID, nullable=True),
        *_timestamps(),
        sa.CheckConstraint(STATUS_CHECK, name="chk_problems_validation_status"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_problems_created_by", ondelete="RESTRICT", onupdate="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_problems_updated_by", ondelete="RESTRICT", onupdate="CASCADE"),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_problems_created_by", "problems", ["created_by"])
    op.create_index("idx_problems_updated_by", "problems", ["updated_by"])

    # position = the number of the cause (Causa 1, 2, 3): the statistics are kept by problem
    # id and cause number, so they survive a correction of the text.
    op.create_table(
        "problem_causes",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("problem_id", ID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.UniqueConstraint("problem_id", "position", name="uq_problem_causes_problem_position"),
        sa.CheckConstraint("position >= 1", name="chk_problem_causes_position"),
        sa.ForeignKeyConstraint(
            ["problem_id"], ["problems.id"], name="fk_problem_causes_problem", ondelete="CASCADE", onupdate="CASCADE"
        ),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "cause_solutions",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("cause_id", ID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.UniqueConstraint("cause_id", "position", name="uq_cause_solutions_cause_position"),
        sa.CheckConstraint("position >= 1", name="chk_cause_solutions_position"),
        sa.ForeignKeyConstraint(
            ["cause_id"], ["problem_causes.id"], name="fk_cause_solutions_cause", ondelete="CASCADE", onupdate="CASCADE"
        ),
        **TABLE_OPTIONS,
    )

    # Flags. No row = no restriction (valid for every line / model).
    op.create_table(
        "problem_lines",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("problem_id", ID, nullable=False),
        sa.Column("line_id", ID, nullable=False),
        sa.UniqueConstraint("problem_id", "line_id", name="uq_problem_lines_problem_line"),
        sa.ForeignKeyConstraint(
            ["problem_id"], ["problems.id"], name="fk_problem_lines_problem", ondelete="CASCADE", onupdate="CASCADE"
        ),
        sa.ForeignKeyConstraint(["line_id"], ["production_lines.id"], name="fk_problem_lines_line", ondelete="RESTRICT", onupdate="RESTRICT"),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_problem_lines_line", "problem_lines", ["line_id"])

    op.create_table(
        "problem_components",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("problem_id", ID, nullable=False),
        sa.Column("line_id", ID, nullable=False),
        sa.Column("component_id", ID, nullable=False),
        sa.UniqueConstraint("problem_id", "component_id", name="uq_problem_components_problem_component"),
        # The line of the component must be flagged on the same problem. CASCADE: removing the
        # line flag (or the problem, through problem_lines) removes the component flags with it.
        sa.ForeignKeyConstraint(
            ["problem_id", "line_id"],
            ["problem_lines.problem_id", "problem_lines.line_id"],
            name="fk_problem_components_problem_line",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        # line_id must be the line of the component.
        sa.ForeignKeyConstraint(
            ["component_id", "line_id"],
            ["components.id", "components.line_id"],
            name="fk_problem_components_component",
            ondelete="RESTRICT",
            onupdate="RESTRICT",
        ),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_problem_components_problem_line", "problem_components", ["problem_id", "line_id"])
    op.create_index("idx_problem_components_component_line", "problem_components", ["component_id", "line_id"])

    op.create_table(
        "problem_models",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("problem_id", ID, nullable=False),
        sa.Column("model_id", ID, nullable=False),
        sa.UniqueConstraint("problem_id", "model_id", name="uq_problem_models_problem_model"),
        sa.ForeignKeyConstraint(
            ["problem_id"], ["problems.id"], name="fk_problem_models_problem", ondelete="CASCADE", onupdate="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["model_id"], ["product_models.id"], name="fk_problem_models_model", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_problem_models_model", "problem_models", ["model_id"])

    op.create_table(
        "problem_variants",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("problem_id", ID, nullable=False),
        sa.Column("variant_id", ID, nullable=False),
        sa.UniqueConstraint("problem_id", "variant_id", name="uq_problem_variants_problem_variant"),
        sa.ForeignKeyConstraint(
            ["problem_id"], ["problems.id"], name="fk_problem_variants_problem", ondelete="CASCADE", onupdate="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"], ["model_variants.id"], name="fk_problem_variants_variant", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_problem_variants_variant", "problem_variants", ["variant_id"])

    # A full copy of the problem (texts and flags, as JSON text: portable on both backends) at
    # every change, and of its last state when it is deleted. problem_id has no foreign key on
    # purpose: the history of a deleted problem must stay.
    op.create_table(
        "problems_history",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("problem_id", ID, nullable=False),
        sa.Column("operation", sa.String(10), nullable=False),
        sa.Column("changed_by", ID, nullable=True),
        sa.Column("changed_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.Column("validation_status", sa.String(10), nullable=False),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "operation IN (" + ", ".join(f"'{name}'" for name in OPERATIONS) + ")", name="chk_problems_history_operation"
        ),
        sa.ForeignKeyConstraint(
            ["changed_by"], ["users.id"], name="fk_problems_history_user", ondelete="SET NULL", onupdate="CASCADE"
        ),
        **TABLE_OPTIONS,
    )
    op.create_index("idx_problems_history_problem", "problems_history", ["problem_id"])
    op.create_index("idx_problems_history_user", "problems_history", ["changed_by"])


def _copy_plant() -> None:
    """Keeps the plant set at installation: the only registry data carried over from 2.x."""
    op.execute(
        "INSERT INTO plant (code, name) "
        "SELECT code, name FROM assets WHERE asset_type = 'plant' ORDER BY id LIMIT 1"
    )


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")
