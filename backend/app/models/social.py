"""The social side of Wander: traveller profiles, follows, posts with photos/videos, likes, comments,
blocks and reports.

Design notes
- A profile is separate from the login account (users): an account can exist (and plan trips)
  without ever creating a public identity, and auth data never mixes with public data.
- Follows to a private profile start as "pending" until the owner accepts.
- A block is symmetric in effect: neither side can see, follow, comment on or message the other.
- Media files live in object storage (services/media_store.py); rows keep only storage keys.
- Counters (followers, likes...) are computed by query, not stored, so they can never drift.
"""
import uuid

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.sql import func

from app.database import Base


class Profile(Base):
    __tablename__ = "profiles"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    username = Column(String(30), nullable=False, unique=True)  # always stored lowercase
    display_name = Column(String(50), nullable=False)
    bio = Column(String(300), nullable=True)
    home_city = Column(String(80), nullable=True)
    travel_styles = Column(ARRAY(String), nullable=True)
    avatar_key = Column(String(300), nullable=True)
    is_private = Column(Boolean, nullable=False, default=False, server_default="false")
    adult_confirmed_at = Column(DateTime(timezone=True), nullable=False)  # the 18+ confirmation
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class Follow(Base):
    __tablename__ = "follows"
    __table_args__ = (
        CheckConstraint("follower_id <> followee_id", name="ck_follow_not_self"),
        CheckConstraint("status in ('pending', 'accepted')", name="ck_follow_status"),
        Index("ix_follows_followee", "followee_id", "status"),
    )

    follower_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    followee_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    status = Column(String(10), nullable=False, default="accepted")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Block(Base):
    __tablename__ = "blocks"
    __table_args__ = (CheckConstraint("blocker_id <> blocked_id", name="ck_block_not_self"), Index("ix_blocks_blocked", "blocked_id"))

    blocker_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    blocked_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint("status in ('processing', 'ready', 'failed')", name="ck_post_status"),
        Index("ix_posts_author_created", "author_id", "created_at"),
        Index("ix_posts_created", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    author_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    caption = Column(Text, nullable=True)
    hidden_at = Column(DateTime(timezone=True), nullable=True)  # taken down by a moderator
    place = Column(String(120), nullable=True)
    trip_id = Column(UUID(as_uuid=True), ForeignKey("trips.id", ondelete="SET NULL"), nullable=True)
    # videos are processed in the background; a post is shown to others only once it's "ready"
    status = Column(String(12), nullable=False, default="ready")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PostMedia(Base):
    __tablename__ = "post_media"
    __table_args__ = (
        CheckConstraint("kind in ('image', 'video')", name="ck_media_kind"),
        Index("ix_post_media_post", "post_id", "position"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    post_id = Column(UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    position = Column(Integer, nullable=False)
    kind = Column(String(8), nullable=False)
    key = Column(String(300), nullable=True)  # the full-size file (null until a video is processed)
    thumb_key = Column(String(300), nullable=True)  # small image for grids (the poster frame for videos)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    duration = Column(Float, nullable=True)  # seconds, videos only


class PostLike(Base):
    __tablename__ = "post_likes"
    __table_args__ = (Index("ix_post_likes_user", "user_id"),)

    post_id = Column(UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = (Index("ix_comments_post_created", "post_id", "created_at"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    post_id = Column(UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    author_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    body = Column(String(1000), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("target_type in ('user', 'post', 'comment', 'message')", name="ck_report_target"),
        CheckConstraint("status in ('open', 'actioned', 'dismissed')", name="ck_report_status"),
        Index("ix_reports_status_created", "status", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reporter_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_type = Column(String(10), nullable=False)
    target_id = Column(UUID(as_uuid=True), nullable=False)
    reason = Column(String(30), nullable=False)
    details = Column(String(1000), nullable=True)
    status = Column(String(10), nullable=False, default="open", server_default="open")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(20), nullable=True)  # what the moderator did: dismissed / hid_post / suspended
