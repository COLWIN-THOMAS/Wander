"""add users.name

Revision ID: b7e2f4c91d03
Revises: a41c9d2e7b10
Create Date: 2026-11-20 10:00:00.000000

Existing users keep name NULL; the app falls back to the email's local part when greeting them.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7e2f4c91d03'
down_revision: Union[str, Sequence[str], None] = 'a41c9d2e7b10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('name', sa.String(length=80), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'name')
