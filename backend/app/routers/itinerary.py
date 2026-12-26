from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_owned_trip
from app.models.trip import Trip
from app.schemas.itinerary import ItineraryResponse, RegenerateRequest
import uuid
from typing import Literal, Optional

from app.services import edits, llm, locate, longtrip, reported_prices, planner, rain, replan, usage, analytics
from app.services.itinerary_view import load_days

router = APIRouter(prefix="/itinerary", tags=["itinerary"])


@router.get("/{trip_id}", response_model=ItineraryResponse)
def get_itinerary(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    return {"days": load_days(db, trip.id)}


@router.post("/{trip_id}/regenerate", response_model=ItineraryResponse)
def regenerate(payload: RegenerateRequest, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Rebuilds the itinerary. If some days have already started (ticked visited, or their date has passed) those
    days are kept exactly as they are and only the days after them are rebuilt, from the budget that is left."""
    ch = payload.changes
    try:
        with usage.paid(db, trip.user_id, "plan"):
            replan.apply_changes(
                db, trip,
                budget_total=ch.budget_total, days_count=ch.days_count,
                preferences=ch.preferences, instructions=ch.instructions,
            )
    except longtrip.StillPlanning as e:
        raise HTTPException(status_code=409, detail=str(e))
    except planner.PlanError as e:
        raise HTTPException(status_code=422, detail=planner.explain(e, ch.budget_total or trip.budget_total))
    except llm.LLMUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    db.commit()
    return {"days": load_days(db, trip.id)}


@router.get("/{trip_id}/rain-risk")
def rain_risk(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Days ahead where rain is likely and the plan has outdoor stops."""
    return {"days": rain.risks(db, trip)}


class RainSwap(BaseModel):
    day_number: int = Field(ge=1, le=30)


@router.post("/{trip_id}/rain-swap")
def rain_swap(payload: RainSwap, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Swap that day's outdoor stops for indoor ones; everything else stays as it is."""
    try:
        with usage.paid(db, trip.user_id, "edit"):
            swapped = rain.swap_day(db, trip, payload.day_number)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except llm.LLMUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    db.commit()
    return {"swapped": swapped, "days": load_days(db, trip.id)}


class SwapRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=200)


class AddRequest(BaseModel):
    wish: str = Field(min_length=2, max_length=200)
    category: Literal["restaurant", "attraction"] = "attraction"
    time_slot: Optional[Literal["morning", "afternoon", "evening", "night"]] = None


def _edit(db: Session, trip: Trip, fn, paid: bool = True):
    try:
        if paid:  # swaps and additions ask the AI; removing a stop doesn't
            with usage.paid(db, trip.user_id, "edit"):
                result = fn()
        else:
            result = fn()
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except edits.EditError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except llm.LLMUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    db.commit()
    return {**result, "days": load_days(db, trip.id)}


@router.post("/{trip_id}/items/{item_id}/swap")
def swap_item(item_id: uuid.UUID, payload: SwapRequest, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Swap one stop for a different real place in the same slot. The old one is never suggested again."""
    analytics.track(db, trip.user_id, "stop_swapped", destination=trip.destination)
    return _edit(db, trip, lambda: edits.swap_item(db, trip, edits.owned_item(db, trip, item_id), payload.reason))


@router.delete("/{trip_id}/items/{item_id}")
def remove_item(item_id: uuid.UUID, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    analytics.track(db, trip.user_id, "stop_removed", destination=trip.destination)
    return _edit(db, trip, lambda: edits.remove_item(db, trip, edits.owned_item(db, trip, item_id)), paid=False)


@router.post("/{trip_id}/days/{day_number}/add")
def add_item(day_number: int, payload: AddRequest, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Add one stop matching what the traveller asked for, e.g. "a famous church" or "street food"."""
    analytics.track(db, trip.user_id, "stop_added", destination=trip.destination)
    return _edit(db, trip, lambda: edits.add_item(db, trip, day_number, payload.wish, payload.category, payload.time_slot))


class UndoRequest(BaseModel):
    item_id: Optional[uuid.UUID] = None  # set when undoing a swap; None when bringing a skipped stop back
    day_number: int = Field(ge=1, le=60)
    place_name: str = Field(min_length=1, max_length=200)
    category: Literal["restaurant", "attraction"]
    estimated_cost: float = Field(ge=0, le=1_000_000)
    notes: Optional[str] = Field(default=None, max_length=300)
    time_slot: Optional[Literal["morning", "afternoon", "evening", "night"]] = None
    order_in_day: int = Field(default=1, ge=0, le=500)
    place_id: Optional[str] = Field(default=None, max_length=300)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    photo_name: Optional[str] = Field(default=None, max_length=2000)
    photo_author: Optional[str] = Field(default=None, max_length=200)


@router.post("/{trip_id}/undo")
def undo_edit(payload: UndoRequest, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Put back what a swap or skip just changed, using the `undo` snapshot that edit returned."""
    return _edit(db, trip, lambda: edits.restore(db, trip, payload.model_dump()))


@router.post("/{trip_id}/locate")
def locate_places(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Find the real place (photo and map pin) for any stop that hasn't been looked up yet."""
    found = locate.locate_trip(db, trip)
    return {"located": found, "days": load_days(db, trip.id)}


class PriceReport(BaseModel):
    actual: Optional[float] = Field(default=None, ge=0, le=1_000_000)  # what they actually paid / saw, if they know
    note: Optional[str] = Field(default=None, max_length=200)


@router.post("/{trip_id}/items/{item_id}/price-report", status_code=202)
def report_price(item_id: uuid.UUID, payload: PriceReport, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """"This price looks wrong": collected to improve estimates (counted per destination and place)."""
    from app.services import limits
    if limits.blocked("price:" + str(trip.user_id), 30, 86400):
        raise HTTPException(status_code=429, detail="Thanks - we've had lots of reports from you today.")
    limits.add("price:" + str(trip.user_id), 86400)
    item = edits.owned_item(db, trip, item_id)
    analytics.track(db, trip.user_id, "price_reported", destination=trip.destination, place=item.place_name,
                    category=item.category, estimate=float(item.estimated_cost), actual=payload.actual,
                    travellers=trip.travellers or 1, note=payload.note, place_id=item.place_id)
    db.commit()
    reported_prices.forget()  # later plans use it straight away
    return {"ok": True}
