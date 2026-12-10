"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
"""

import sqlalchemy as sa
from alembic import op
${imports if imports else ""}
revision: str = ${repr(up_revision)}
down_revision: str | None = ${repr(down_revision)}
branch_labels: str | None = ${repr(branch_labels)}
depends_on: str | None = ${repr(depends_on)}


def upgrade() -> None:
    """Describe the change."""
    # The same revision runs on MySQL and on SQLite: where they differ, branch on
    # op.get_context().dialect.name (see 0002_unified_role).
    # SQLite can only add a column or an index in place: any other change to a table goes
    # through "with op.batch_alter_table(...)", which recreates it from what SQLAlchemy
    # reads back. Two things cannot be read back and must be passed every time:
    #   table_kwargs={"sqlite_autoincrement": True}
    #   reflect_args=[sa.Column("username", sa.String(50, collation="NOCASE"), nullable=False)]
    #     (COLLATE NOCASE: users.username and product_families.family_name)
    # and every CHECK constraint needs a name, or batch mode drops it.
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")
