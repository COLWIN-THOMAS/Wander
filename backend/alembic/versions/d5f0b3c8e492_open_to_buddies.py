"""trips.open_to_buddies (opt-in travel-buddy discovery)

Revision ID: d5f0b3c8e492
Revises: c4e9a2b7d381
"""
import sqlalchemy as sa
from alembic import op

revision = "d5f0b3c8e492"
down_revision = "c4e9a2b7d381"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("open_to_buddies", sa.Boolean, nullable=False, server_default="false"))
    op.create_index("ix_trips_buddies", "trips", ["open_to_buddies", "start_date"], postgresql_where=sa.text("open_to_buddies"))


def downgrade() -> None:
    op.drop_index("ix_trips_buddies", table_name="trips")
    op.drop_column("trips", "open_to_buddies")
