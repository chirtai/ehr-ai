"""terminology schema

Revision ID: 1ec08d9ba571
Revises: 3790156cca29
Create Date: 2026-10-31 16:27:17.563981

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1ec08d9ba571'
down_revision: Union[str, Sequence[str], None] = '3790156cca29'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE SCHEMA IF NOT EXISTS terminology")
    op.execute("""
        CREATE TABLE terminology.concept (
            system text NOT NULL,      -- RXNORM | SNOMED | ICD10 | ICD10CM
            code   text NOT NULL,
            display text NOT NULL,
            tag    text,               -- SNOMED semantic tag, or RxNorm term type (IN, SCD...)
            PRIMARY KEY (system, code))""")
    op.execute("""
        CREATE TABLE terminology.term (
            system text NOT NULL, code text NOT NULL,
            term text NOT NULL,        -- original string
            norm text NOT NULL,        -- normalized string used for matching
            kind text NOT NULL)""")    
    op.execute("""
        CREATE TABLE terminology.relation (
            system text NOT NULL, source_code text NOT NULL,
            rel text NOT NULL, target_code text NOT NULL)""")
    op.execute("CREATE INDEX ix_term_norm ON terminology.term (system, norm)")
    op.execute("CREATE INDEX ix_term_code ON terminology.term (system, code)")
    op.execute("CREATE INDEX ix_term_trgm ON terminology.term USING gin (norm gin_trgm_ops)")
    op.execute("CREATE INDEX ix_rel_src ON terminology.relation (system, source_code, rel)")
    op.execute("CREATE INDEX ix_rel_dst ON terminology.relation (system, target_code, rel)")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP SCHEMA terminology CASCADE")
