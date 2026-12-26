"""social: profiles, follows, blocks, posts and their media, likes, comments, reports

Revision ID: c1d4e7f2a905
Revises: b9e5c2d7a318
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c1d4e7f2a905"
down_revision = "b9e5c2d7a318"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def _user(name, **kw):
    return sa.Column(name, UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), **kw)


def upgrade():
    op.create_table(
        "profiles",
        _user("user_id", primary_key=True),
        sa.Column("username", sa.String(30), nullable=False, unique=True),
        sa.Column("display_name", sa.String(50), nullable=False),
        sa.Column("bio", sa.String(300)),
        sa.Column("home_city", sa.String(80)),
        sa.Column("travel_styles", postgresql.ARRAY(sa.String())),
        sa.Column("avatar_key", sa.String(300)),
        sa.Column("is_private", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("adult_confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "follows",
        _user("follower_id", primary_key=True),
        _user("followee_id", primary_key=True),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("follower_id <> followee_id", name="ck_follow_not_self"),
        sa.CheckConstraint("status in ('pending', 'accepted')", name="ck_follow_status"),
    )
    op.create_index("ix_follows_followee", "follows", ["followee_id", "status"])
    op.create_table(
        "blocks",
        _user("blocker_id", primary_key=True),
        _user("blocked_id", primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("blocker_id <> blocked_id", name="ck_block_not_self"),
    )
    op.create_index("ix_blocks_blocked", "blocks", ["blocked_id"])
    op.create_table(
        "posts",
        sa.Column("id", UUID, primary_key=True),
        _user("author_id", nullable=False),
        sa.Column("caption", sa.Text()),
        sa.Column("place", sa.String(120)),
        sa.Column("trip_id", UUID, sa.ForeignKey("trips.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status in ('processing', 'ready', 'failed')", name="ck_post_status"),
    )
    op.create_index("ix_posts_author_created", "posts", ["author_id", "created_at"])
    op.create_index("ix_posts_created", "posts", ["created_at"])
    op.create_table(
        "post_media",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("post_id", UUID, sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("key", sa.String(300)),
        sa.Column("thumb_key", sa.String(300)),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("duration", sa.Float()),
        sa.CheckConstraint("kind in ('image', 'video')", name="ck_media_kind"),
    )
    op.create_index("ix_post_media_post", "post_media", ["post_id", "position"])
    op.create_table(
        "post_likes",
        sa.Column("post_id", UUID, sa.ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
        _user("user_id", primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_post_likes_user", "post_likes", ["user_id"])
    op.create_table(
        "comments",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("post_id", UUID, sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False),
        _user("author_id", nullable=False),
        sa.Column("body", sa.String(1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_comments_post_created", "comments", ["post_id", "created_at"])
    op.create_table(
        "reports",
        sa.Column("id", UUID, primary_key=True),
        _user("reporter_id", nullable=False),
        sa.Column("target_type", sa.String(10), nullable=False),
        sa.Column("target_id", UUID, nullable=False),
        sa.Column("reason", sa.String(30), nullable=False),
        sa.Column("details", sa.String(1000)),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("target_type in ('user', 'post', 'comment', 'message')", name="ck_report_target"),
        sa.CheckConstraint("status in ('open', 'actioned', 'dismissed')", name="ck_report_status"),
    )
    op.create_index("ix_reports_status_created", "reports", ["status", "created_at"])


def downgrade():
    for t in ("reports", "comments", "post_likes", "post_media", "posts", "blocks", "follows", "profiles"):
        op.drop_table(t)
