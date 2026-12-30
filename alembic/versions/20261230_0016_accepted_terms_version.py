"""user.accepted_terms_version: which version of the CGU the user accepted

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-30 10:00:00.000000

No backfill: existing users (NULL) accept the current version at their next visit.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0016'
down_revision: str | None = '0015'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('user', sa.Column('accepted_terms_version', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('user', 'accepted_terms_version')
