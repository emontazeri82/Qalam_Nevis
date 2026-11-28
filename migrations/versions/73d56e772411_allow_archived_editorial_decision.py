"""Allow archived editorial decision

Revision ID: 73d56e772411
Revises: bc11c3b5695b
Create Date: 2026-11-23 18:17:02.391580

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '73d56e772411'
down_revision = 'bc11c3b5695b'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_editorial_reviews_decision",
        "editorial_reviews",
        type_="check",
    )

    op.create_check_constraint(
        "ck_editorial_reviews_decision",
        "editorial_reviews",
        "decision IN ('approved', 'changes_requested', "
        "'rejected', 'archived')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_editorial_reviews_decision",
        "editorial_reviews",
        type_="check",
    )

    op.create_check_constraint(
        "ck_editorial_reviews_decision",
        "editorial_reviews",
        "decision IN ('approved', 'changes_requested', 'rejected')",
    )
