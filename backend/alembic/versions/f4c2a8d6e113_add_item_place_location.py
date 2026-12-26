"""itinerary_items: the real Google place behind each stop (id, coordinates, one photo)

place_id is NULL until we've tried to find the place, and "" if we tried and found nothing,
so a stop is only ever looked up once.

Revision ID: f4c2a8d6e113
Revises: e1f3a7b9c204
"""
from alembic import op
import sqlalchemy as sa

revision = "f4c2a8d6e113"
down_revision = "e1f3a7b9c204"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("itinerary_items", sa.Column("place_id", sa.String(300), nullable=True))
    op.add_column("itinerary_items", sa.Column("lat", sa.Float(), nullable=True))
    op.add_column("itinerary_items", sa.Column("lon", sa.Float(), nullable=True))
    op.add_column("itinerary_items", sa.Column("photo_name", sa.Text(), nullable=True))


def downgrade():
    for col in ("photo_name", "lon", "lat", "place_id"):
        op.drop_column("itinerary_items", col)
