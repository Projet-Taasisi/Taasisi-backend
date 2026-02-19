"""Add PROMOTION_ESSAI_GRATUIT to ActionAuditEnum

Revision ID: a3f7e2b1c4d9
Revises: 9c81344fffec
Create Date: 2026-02-19 05:33:00.000000

"""

from alembic import op


# revision identifiers, used by Alembic.
revision = "a3f7e2b1c4d9"
down_revision = "9c81344fffec"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add new enum value PROMOTION_ESSAI_GRATUIT to actionauditenum
    # PostgreSQL requires ALTER TYPE to add new enum values
    op.execute(
        "ALTER TYPE actionauditenum ADD VALUE IF NOT EXISTS 'PROMOTION_ESSAI_GRATUIT'"
    )


def downgrade() -> None:
    # PostgreSQL does not support removing enum values directly.
    # To downgrade, you would need to:
    # 1. Create a new type without the value
    # 2. Update columns to use the new type
    # 3. Drop the old type
    # This is intentionally left as a no-op for safety.
    pass
