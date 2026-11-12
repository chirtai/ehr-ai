"""nightly jobs schema

Revision ID: 2b3dede6e17c
Revises: 83fbe991bb2b
Create Date: 2026-11-12 23:27:51.118812

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from jobs.schema import DOWNGRADE, UPGRADE


# revision identifiers, used by Alembic.
revision: str = '2b3dede6e17c'
down_revision: Union[str, Sequence[str], None] = '83fbe991bb2b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    for stmt in UPGRADE:
        op.execute(stmt)


def downgrade() -> None:
    """Downgrade schema."""
    for stmt in DOWNGRADE:         # WARNING: drops the ops and research schemas with their data
        op.execute(stmt)
