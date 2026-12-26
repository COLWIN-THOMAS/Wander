"""trips.build: long trips planned base by base

Revision ID: a8c3e6f1b725
Revises: f7b2d5e0a614
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a8c3e6f1b725"
down_revision = "f7b2d5e0a614"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("build", postgresql.JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("trips", "build")
