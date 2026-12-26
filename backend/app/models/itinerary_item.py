import uuid
from sqlalchemy import Column, String, Integer, Numeric, Boolean, Float, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base

class ItineraryItem(Base):
    __tablename__ = "itinerary_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    day_id = Column(UUID(as_uuid=True), ForeignKey("days.id", ondelete="CASCADE"), nullable=False)
    place_name = Column(String, nullable=False)
    category = Column(String, nullable=False)  # 'hotel' | 'restaurant' | 'attraction' | 'transport'
    estimated_cost = Column(Numeric, nullable=False)
    visited = Column(Boolean, nullable=False, default=False)
    order_in_day = Column(Integer, nullable=False)
    notes = Column(String, nullable=True)
    time_slot = Column(String(12), nullable=True)  # 'morning' | 'afternoon' | 'evening' | 'night'; NULL on older plans
    # The real Google place behind this stop, found by services/locate.py.
    # NULL = not looked up yet; "" = looked up, nothing reliable found.
    place_id = Column(String(300), nullable=True)
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)
    photo_name = Column(Text, nullable=True)
    photo_author = Column(String(200), nullable=True)  # Google requires crediting the photographer

    def clear_place(self) -> None:
        """The stop became a different place: forget the old location so it's looked up again."""
        self.place_id = self.lat = self.lon = self.photo_name = self.photo_author = None
