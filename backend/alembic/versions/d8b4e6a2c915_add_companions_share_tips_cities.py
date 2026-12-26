"""add trip origin/companions/share/tips/story, day city, expense payer and split

Revision ID: d8b4e6a2c915
Revises: c3a9d1e5f720
Create Date: 2026-11-21 10:00:00.000000

All nullable and additive: existing trips are single-city, solo, unshared, with no tips or story yet.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'd8b4e6a2c915'
down_revision: Union[str, Sequence[str], None] = 'c3a9d1e5f720'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('trips', sa.Column('cities', postgresql.ARRAY(sa.String()), nullable=True))
    op.add_column('trips', sa.Column('origin', sa.String(length=100), nullable=True))
    op.add_column('trips', sa.Column('companions', postgresql.ARRAY(sa.String()), nullable=True))
    op.add_column('trips', sa.Column('share_token', sa.String(length=64), nullable=True))
    op.create_unique_constraint('uq_trips_share_token', 'trips', ['share_token'])
    op.add_column('trips', sa.Column('tips', postgresql.JSONB(), nullable=True))
    op.add_column('trips', sa.Column('story', sa.Text(), nullable=True))
    op.add_column('days', sa.Column('city', sa.String(length=100), nullable=True))
    op.add_column('expenses', sa.Column('paid_by', sa.String(length=60), nullable=True))
    op.add_column('expenses', sa.Column('split_between', postgresql.ARRAY(sa.String()), nullable=True))


def downgrade() -> None:
    op.drop_column('expenses', 'split_between')
    op.drop_column('expenses', 'paid_by')
    op.drop_column('days', 'city')
    op.drop_column('trips', 'story')
    op.drop_column('trips', 'tips')
    op.drop_constraint('uq_trips_share_token', 'trips', type_='unique')
    op.drop_column('trips', 'share_token')
    op.drop_column('trips', 'companions')
    op.drop_column('trips', 'origin')
    op.drop_column('trips', 'cities')
