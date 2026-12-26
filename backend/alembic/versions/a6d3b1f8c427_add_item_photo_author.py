"""itinerary_items.photo_author: Google requires crediting the photographer next to the photo

Revision ID: a6d3b1f8c427
Revises: f4c2a8d6e113
"""
from alembic import op
import sqlalchemy as sa

revision = "a6d3b1f8c427"
down_revision = "f4c2a8d6e113"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("itinerary_items", sa.Column("photo_author", sa.String(200), nullable=True))
    # stops located before this had their first photo picked, which is sometimes a watermarked
    # stock preview; look them up again so they get the better photo choice and a credit
    op.execute("UPDATE itinerary_items SET place_id = NULL, lat = NULL, lon = NULL, photo_name = NULL")


def downgrade():
    op.drop_column("itinerary_items", "photo_author")
