"""users.is_active: accounts are deactivated, never deleted (sessions and history point at them).

Revision ID: 0006_users_active
Revises: 0005_history_validation

Adding a column is one of the few changes SQLite does in place (ALTER TABLE ADD COLUMN),
so no table is recreated here. Existing users stay active.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0006_users_active"
down_revision: str | None = "0005_history_validation"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Adds users.is_active, true for every existing user."""
    op.add_column("users", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")))


def downgrade() -> None:
    """Not supported: going back means restoring the backup taken before the upgrade."""
    raise NotImplementedError("Downgrades are not supported: restore the backup taken before upgrading")
