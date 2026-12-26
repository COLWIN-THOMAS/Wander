import uuid
from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String, unique=True, nullable=False)
    name = Column(String(80), nullable=True)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    email_verified_at = Column(DateTime(timezone=True), nullable=True)
    # bumped on password change/reset and "sign out everywhere": every older login stops working
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    terms_accepted_at = Column(DateTime(timezone=True), nullable=True)
    is_admin = Column(Boolean, nullable=False, default=False, server_default="false")
    banned_at = Column(DateTime(timezone=True), nullable=True)  # suspended by a moderator
    ban_reason = Column(String(300), nullable=True)
