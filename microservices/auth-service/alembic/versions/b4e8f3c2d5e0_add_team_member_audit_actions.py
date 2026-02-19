"""Add TEAM_MEMBER actions to ActionAuditEnum

Revision ID: b4e8f3c2d5e0
Revises: a3f7e2b1c4d9
Create Date: 2026-02-19 06:40:00.000000

"""

from alembic import op


# revision identifiers, used by Alembic.
revision = "b4e8f3c2d5e0"
down_revision = "a3f7e2b1c4d9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add new enum values to actionauditenum
    op.execute(
        "ALTER TYPE actionauditenum ADD VALUE IF NOT EXISTS 'TEAM_MEMBER_CREATED'"
    )
    op.execute(
        "ALTER TYPE actionauditenum ADD VALUE IF NOT EXISTS 'TEAM_MEMBER_UPDATED'"
    )
    op.execute(
        "ALTER TYPE actionauditenum ADD VALUE IF NOT EXISTS 'TEAM_MEMBER_DELETED'"
    )


def downgrade() -> None:
    pass
