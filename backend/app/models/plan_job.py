"""Background planning work for long trips, kept in the database so it survives a server restart:
a job that was running when the server stopped is picked up again once its lease runs out, by this
server or any other."""
import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.sql import func

from app.database import Base


class PlanJob(Base):
    __tablename__ = "plan_jobs"
    __table_args__ = (Index("ix_plan_jobs_status_run_after", "status", "run_after"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trip_id = Column(UUID(as_uuid=True), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    part = Column(Integer, nullable=False)
    payload = Column(JSONB, nullable=False)  # {slots, route, share, gen}
    status = Column(String(12), nullable=False, default="queued")  # queued | running | done | failed
    attempts = Column(Integer, nullable=False, default=0)
    run_after = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)  # also the lease end while running
    last_error = Column(String(300), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
