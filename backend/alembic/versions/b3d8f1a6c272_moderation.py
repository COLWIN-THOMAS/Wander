"""moderation: hidden posts and report outcomes

Revision ID: b3d8f1a6c272
Revises: a2c7e9d4f150
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b3d8f1a6c272"
down_revision = "a2c7e9d4f150"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("posts", sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("reports", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("reports", sa.Column("resolved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("reports", sa.Column("action", sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column("reports", "action")
    op.drop_column("reports", "resolved_by")
    op.drop_column("reports", "resolved_at")
    op.drop_column("posts", "hidden_at")
