"""trips.plan_checks: what the plan's final check fixed

Revision ID: e6a1c4d9f503
Revises: d5f0b3c8e492
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e6a1c4d9f503"
down_revision = "d5f0b3c8e492"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("plan_checks", postgresql.JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("trips", "plan_checks")
