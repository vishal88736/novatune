"""add voice_inferred mood source

Revision ID: c4f1a2b7e9d3
Revises: 18d6a3d9fd4a
Create Date: 2026-12-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = "c4f1a2b7e9d3"
down_revision: Union[str, None] = "18d6a3d9fd4a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # PostgreSQL enums are append-only: new values cannot be removed, so the
    # downgrade is intentionally a no-op.
    op.execute("ALTER TYPE moodsource ADD VALUE IF NOT EXISTS 'voice_inferred'")


def downgrade() -> None:
    pass
