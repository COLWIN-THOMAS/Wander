import uuid
from typing import Optional
from pydantic import BaseModel, ConfigDict


class ItineraryItemResponse(BaseModel):
    id: uuid.UUID
    place_name: str
    category: str
    estimated_cost: float
    actual_cost: float = 0.0  # derived: SUM(expenses) linked to this item, never stored
    visited: bool
    order_in_day: int
    notes: Optional[str] = None
    time_slot: Optional[str] = None
    place_id: Optional[str] = None  # None = not looked up yet, "" = no reliable match
    lat: Optional[float] = None
    lon: Optional[float] = None
    photo: Optional[str] = None  # signed, relative link to a photo of the place
    photo_author: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
