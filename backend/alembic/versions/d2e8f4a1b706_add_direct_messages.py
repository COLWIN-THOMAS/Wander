"""direct messages: conversations (direct and group), members with request/active status, messages

Revision ID: d2e8f4a1b706
Revises: c1d4e7f2a905
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d2e8f4a1b706"
down_revision = "c1d4e7f2a905"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade():
    op.create_table(
        "conversations",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("title", sa.String(60)),
        sa.Column("direct_key", sa.String(80), unique=True),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind in ('direct', 'group')", name="ck_conversation_kind"),
    )
    op.create_table(
        "conversation_members",
        sa.Column("conversation_id", UUID, sa.ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.String(8), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_read_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status in ('active', 'request', 'left')", name="ck_member_status"),
        sa.CheckConstraint("role in ('owner', 'member')", name="ck_member_role"),
    )
    op.create_index("ix_conversation_members_user", "conversation_members", ["user_id", "status"])
    op.create_table(
        "messages",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("conversation_id", UUID, sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.Text()),
        sa.Column("post_id", UUID, sa.ForeignKey("posts.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("unsent_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_messages_conversation_created", "messages", ["conversation_id", "created_at"])


def downgrade():
    op.drop_table("messages")
    op.drop_table("conversation_members")
    op.drop_table("conversations")
