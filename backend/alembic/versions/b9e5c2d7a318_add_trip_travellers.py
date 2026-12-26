"""trips.travellers: how many people the trip is for (costs are for the whole group)

Revision ID: b9e5c2d7a318
Revises: a6d3b1f8c427
"""
from alembic import op
import sqlalchemy as sa

revision = "b9e5c2d7a318"
down_revision = "a6d3b1f8c427"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("trips", sa.Column("travellers", sa.Integer(), nullable=False, server_default="1"))


def downgrade():
    op.drop_column("trips", "travellers")
