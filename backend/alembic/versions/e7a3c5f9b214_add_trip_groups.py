"""link a group chat to a trip (trip groups)

Revision ID: e7a3c5f9b214
Revises: d2e8f4a1b706
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e7a3c5f9b214"
down_revision = "d2e8f4a1b706"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("trip_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_conversations_trip", "conversations", "trips", ["trip_id"], ["id"], ondelete="SET NULL")
    op.create_unique_constraint("uq_conversations_trip", "conversations", ["trip_id"])  # one group per trip


def downgrade() -> None:
    op.drop_constraint("uq_conversations_trip", "conversations", type_="unique")
    op.drop_constraint("fk_conversations_trip", "conversations", type_="foreignkey")
    op.drop_column("conversations", "trip_id")
