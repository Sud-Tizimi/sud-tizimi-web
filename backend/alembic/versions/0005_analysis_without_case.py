"""allow AI analysis of documents that are not attached to a case

Revision ID: 0005_analysis_without_case
Revises: 0004_ai_analyses
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_analysis_without_case"
down_revision: Union[str, None] = "0004_ai_analyses"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("ai_analyses", "case_id", existing_type=sa.String(36), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM ai_analyses WHERE case_id IS NULL")
    op.alter_column("ai_analyses", "case_id", existing_type=sa.String(36), nullable=False)
