"""trips.skipped_places: places the traveller swapped out, so they are never suggested again

Revision ID: e1f3a7b9c204
Revises: d8b4e6a2c915
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "e1f3a7b9c204"
down_revision = "d8b4e6a2c915"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("trips", sa.Column("skipped_places", postgresql.ARRAY(sa.String()), nullable=True))


def downgrade():
    op.drop_column("trips", "skipped_places")
