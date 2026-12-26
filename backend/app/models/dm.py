"""Direct messages between travellers: one-to-one and group conversations.

- One direct conversation per pair (direct_key = the two user ids, sorted), so "Message" never duplicates.
- Each member has a status: "active" (in their inbox), "request" (a message from someone they don't
  follow, or an invite to a group from a stranger - shown under Requests until accepted), or "left".
- last_read_at per member gives unread counts and "Seen".
- A group can be a trip group (trip_id): its active members can see that trip's plan. Leaving or
  being removed from the chat ends that access, so the chat membership is the one source of truth.
- Unsent messages keep their row (so replies and ordering stay intact) but lose their content.
"""
import uuid

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database import Base


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (CheckConstraint("kind in ('direct', 'group')", name="ck_conversation_kind"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind = Column(String(8), nullable=False)
    title = Column(String(60), nullable=True)  # groups only
    direct_key = Column(String(80), nullable=True, unique=True)  # "<smaller id>:<larger id>" for direct chats
    trip_id = Column(UUID(as_uuid=True), ForeignKey("trips.id", ondelete="SET NULL"), nullable=True, unique=True)  # trip groups
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_message_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ConversationMember(Base):
    __tablename__ = "conversation_members"
    __table_args__ = (
        CheckConstraint("status in ('active', 'request', 'left')", name="ck_member_status"),
        CheckConstraint("role in ('owner', 'member')", name="ck_member_role"),
        Index("ix_conversation_members_user", "user_id", "status"),
    )

    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role = Column(String(8), nullable=False, default="member")
    status = Column(String(8), nullable=False, default="active")
    joined_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_read_at = Column(DateTime(timezone=True), nullable=True)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_conversation_created", "conversation_id", "created_at"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    sender_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    body = Column(Text, nullable=True)
    post_id = Column(UUID(as_uuid=True), ForeignKey("posts.id", ondelete="SET NULL"), nullable=True)  # a shared post
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    unsent_at = Column(DateTime(timezone=True), nullable=True)
