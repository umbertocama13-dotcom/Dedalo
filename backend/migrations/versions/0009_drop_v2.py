"""Removes the tables of Dedalo 2.x: families, phases, assets, diagnostics and the old consultation log.

Revision ID: 0009_drop_v2
Revises: 0008_chat_log

The "contract" step of the change started in 0007: the 3.0 registry, problems and chat log
replace them, and no code uses them any more. Their data is not carried over (decided with the
customer: it was only test data); the plant was copied to the new registry by 0007. Users stay.

The desktop app copies the database file before migrating; on a server, take a backup first
(DEPLOY.md): a dropped table cannot be recovered by the migrations.
"""

from alembic import op

revision: str = "0009_drop_v2"
down_revision: str | None = "0008_chat_log"
branch_labels: str | None = None
depends_on: str | None = None

# Children before parents, so every foreign key is gone before the table it points at.
OLD_TABLES = (
    "diagnosis_turns",
    "diagnosis_sessions",
    "usage_counters",
    "diagnostics_history",
    "diagnostics",
    "legacy_components",
    "assets",
    "cycle_phases",
    "product_families",
)


def upgrade() -> None:
    """Drops the 2.x tables."""
    for table in OLD_TABLES:
        op.drop_table(table)


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")
