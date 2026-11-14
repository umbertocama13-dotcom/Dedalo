"""Plant registry: assets (plant > line > station > machine), components, diagnostics.component_id.

Revision ID: 0003_assets
Revises: 0002_unified_role

assets is one table for the whole hierarchy, linked by parent_id; the allowed parent of
each type is enforced by app/services/asset_service.py (a CHECK cannot read another row).
Rows are never deleted, only deactivated (is_active): sessions and future sensor data
keep pointing at them. code is unique among all assets, and among all components, even
inactive ones, so a code is never reused for something else.

diagnostics.affected_component stays as the text shown to the operator; component_id is
the optional stable link used by the machine filter of the chat.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0003_assets"
down_revision: str | None = "0002_unified_role"
branch_labels: str | None = None
depends_on: str | None = None

ID = sa.Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql")
# Codes are compared ignoring case, like usernames: table collation on MySQL, NOCASE on SQLite.
CODE = sa.String(50).with_variant(sa.String(50, collation="NOCASE"), "sqlite")
TABLE_OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
    "sqlite_autoincrement": True,
}
NOW = sa.text("CURRENT_TIMESTAMP")
ASSET_TYPES = ("plant", "line", "station", "machine")


def upgrade() -> None:
    """Creates assets and components and links diagnostics to components."""
    is_sqlite = op.get_context().dialect.name == "sqlite"
    # MySQL refreshes updated_at by itself; SQLite has no ON UPDATE, so the repository sets it.
    updated_at_default = NOW if is_sqlite else sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP")

    op.create_table(
        "assets",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("parent_id", ID, nullable=True),
        sa.Column("asset_type", sa.String(10), nullable=False),
        sa.Column("code", CODE, nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=updated_at_default),
        sa.UniqueConstraint("code", name="uq_assets_code"),
        sa.CheckConstraint(
            "asset_type IN (" + ", ".join(f"'{name}'" for name in ASSET_TYPES) + ")", name="chk_assets_type"
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["assets.id"], name="fk_assets_parent", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.Index("idx_assets_parent", "parent_id"),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "components",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("asset_id", ID, nullable=True),
        sa.Column("code", CODE, nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=updated_at_default),
        sa.UniqueConstraint("code", name="uq_components_code"),
        sa.ForeignKeyConstraint(
            ["asset_id"], ["assets.id"], name="fk_components_asset", ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.Index("idx_components_asset", "asset_id"),
        **TABLE_OPTIONS,
    )

    # SQLite cannot add a foreign key to an existing table: batch mode recreates diagnostics.
    # sqlite_autoincrement is not read back from the database, so it is passed again here;
    # every other constraint of diagnostics is named and survives (see migrations/script.py.mako).
    with op.batch_alter_table("diagnostics", table_kwargs={"sqlite_autoincrement": True}) as batch:
        batch.add_column(sa.Column("component_id", ID, nullable=True))
        batch.create_foreign_key(
            "fk_diagnostics_component", "components", ["component_id"], ["id"], ondelete="RESTRICT", onupdate="RESTRICT"
        )
        batch.create_index("idx_diagnostics_component", ["component_id"])


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")
