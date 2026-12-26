"""add itinerary_items.time_slot, trips.diet, trips.stay_place_id

Revision ID: c3a9d1e5f720
Revises: b7e2f4c91d03
Create Date: 2026-11-20 12:00:00.000000

All nullable: older plans have no time slot (the app infers one from the item's position),
older trips have no diet preference and no explicitly chosen stay.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3a9d1e5f720'
down_revision: Union[str, Sequence[str], None] = 'b7e2f4c91d03'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('itinerary_items', sa.Column('time_slot', sa.String(length=12), nullable=True))
    op.add_column('trips', sa.Column('diet', sa.String(length=10), nullable=True))
    op.add_column('trips', sa.Column('stay_place_id', sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column('trips', 'stay_place_id')
    op.drop_column('trips', 'diet')
    op.drop_column('itinerary_items', 'time_slot')
