import uuid
from sqlalchemy import Boolean, Column, String, Integer, Numeric, Date, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, ARRAY, JSONB
from sqlalchemy import Text
from sqlalchemy.sql import func
from app.database import Base

class Trip(Base):
    __tablename__ = "trips"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    destination = Column(String, nullable=False)
    budget_total = Column(Numeric, nullable=False)
    days_count = Column(Integer, nullable=False)
    start_date = Column(Date, nullable=True)  # NULL = dates not decided yet; day k falls on start_date + (k-1)
    preferences = Column(ARRAY(String))
    diet = Column(String(10), nullable=True)  # 'veg' | 'non_veg' | 'any'
    stay_place_id = Column(String(300), nullable=True)  # Google place id of the stay the traveller picked
    cities = Column(ARRAY(String), nullable=True)  # multi-city trips, in visiting order; NULL = just `destination`
    origin = Column(String(100), nullable=True)  # where the traveller sets off from, for "getting there"
    travellers = Column(Integer, nullable=False, default=1, server_default="1")  # costs are for the whole group
    companions = Column(ARRAY(String), nullable=True)  # names of the people sharing costs, besides "You"
    share_token = Column(String(64), nullable=True, unique=True)  # read-only public link; NULL = not shared
    # opted in to "find travel buddies": others going to the same place around the same time can see
    # the destination, dates and length (never the budget or plan) and message the traveller
    open_to_buddies = Column(Boolean, nullable=False, default=False, server_default="false")
    # the plan's final check: stops moved for opening hours, repeats replaced, budget fits - [{day, place, problem, fix}]
    plan_checks = Column(JSONB, nullable=True)
    # long trips are planned base by base: {"status": building|ready|partial, "region", "segments": [...]}
    build = Column(JSONB, nullable=True)
    tips = Column(JSONB, nullable=True)  # generated once: safety, fair fares, etiquette, emergency numbers
    story = Column(Text, nullable=True)  # generated once the traveller asks for their trip story
    skipped_places = Column(ARRAY(String), nullable=True)  # places the traveller swapped out; never suggested again
    status = Column(String, nullable=False, default="planning")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
