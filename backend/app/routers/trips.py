import datetime
import secrets
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, get_owned_trip
from app.models.trip import Trip
from app.models.user import User
from app.models.day import Day
from app.schemas.trip import TripCreate, TripDatesUpdate, TripDetailResponse, TripResponse, TripSummary
from app.services import dates, deep_links, dm, getting_there, insights, llm, longtrip, social, split, stays, usage, analytics
from app.services.itinerary_view import load_days, spend_total, trip_stats
from app.services.planner import rooms_for

router = APIRouter(prefix="/trips", tags=["trips"])


@router.post("", response_model=TripResponse, status_code=201)
def create_trip(payload: TripCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    trip = Trip(user_id=user.id, **payload.model_dump())
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return trip


@router.get("", response_model=List[TripSummary])
def list_trips(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Every trip the user has made with the app (their history), newest first, with how each one went."""
    trips = db.query(Trip).filter(Trip.user_id == user.id).order_by(Trip.created_at.desc()).all()
    stats = trip_stats(db, [t.id for t in trips])
    out = []
    for t in trips:
        data = TripResponse.model_validate(t).model_dump()
        data.update(stats[t.id])
        out.append(data)
    return out


@router.get("/{trip_id}", response_model=TripDetailResponse)
def get_trip(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    analytics.track(db, trip.user_id, "trip_opened", destination=trip.destination)
    db.commit()
    data = TripResponse.model_validate(trip).model_dump()
    data["days"] = load_days(db, trip.id)
    data["spend_total"] = spend_total(db, trip.id)
    data["build"] = longtrip.view(trip)
    return data


@router.put("/{trip_id}/dates", response_model=TripResponse)
def set_trip_dates(payload: TripDatesUpdate, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Set (or clear) the start date; every day of the itinerary is re-dated to start_date + (day_number - 1)."""
    trip.start_date = payload.start_date
    for day in db.query(Day).filter(Day.trip_id == trip.id).all():
        day.date = dates.day_date(trip.start_date, day.day_number)
    db.commit()
    db.refresh(trip)
    return trip


@router.delete("/{trip_id}", status_code=204)
def delete_trip(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    db.delete(trip)
    db.commit()


@router.get("/{trip_id}/links/hotels")
def hotel_search_link(trip: Trip = Depends(get_owned_trip)):
    """Booking.com search for this trip's destination, prefilled with dates if the trip has them."""
    checkin = trip.start_date or (dates.today_ist() + datetime.timedelta(days=30))
    checkout = dates.end_date(checkin, trip.days_count) or (checkin + datetime.timedelta(days=max(trip.days_count, 1)))
    people = int(trip.travellers or 1)
    return deep_links.booking_hotels(trip.destination, checkin.isoformat(), checkout.isoformat(), people, rooms_for(people))


@router.get("/{trip_id}/links/trains")
def train_search_link(trip: Trip = Depends(get_owned_trip)):
    """Trains for this trip's route (from where they set off, when we know it). IRCTC can't be
    prefilled (see app.services.deep_links), so `irctc` is offered alongside for booking."""
    link = deep_links.train_route_search(trip.origin, trip.destination)
    return {**link, "irctc": deep_links.irctc_train_search()["web_url"]}


class StaySelect(BaseModel):
    place_id: str = Field(min_length=10, max_length=300, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=200)
    nightly_price: float = Field(ge=0, lt=1_000_000)
    city: Optional[str] = Field(default=None, max_length=100)


@router.get("/{trip_id}/stays")
def stay_options(city: Optional[str] = None, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """3-4 real stays whose nightly rate keeps the whole trip within budget, with photos and a booking link.
    Multi-city trips: pass `city` to get the stays for that leg."""
    try:
        with usage.acting_as(trip.user_id, "extra"):  # price estimates count toward the daily AI budget
            return stays.options(db, trip, city)
    except stays.NoNightsError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{trip_id}/stay")
def choose_stay(payload: StaySelect, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Use this stay for every night that hasn't started yet; the rest of the plan is untouched."""
    try:
        nights = stays.select(db, trip, payload.place_id, payload.name, payload.nightly_price, payload.city)
    except stays.NoNightsError as e:
        raise HTTPException(status_code=409, detail=str(e))
    analytics.track(db, trip.user_id, "stay_chosen", destination=trip.destination, nightly=round(payload.nightly_price))
    db.commit()
    return {"nights_updated": nights, "stay_place_id": trip.stay_place_id, "days": load_days(db, trip.id)}


# --- getting there ------------------------------------------------------------------------------

class OriginUpdate(BaseModel):
    origin: str = Field(min_length=2, max_length=100)


@router.put("/{trip_id}/origin")
def set_origin(payload: OriginUpdate, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    trip.origin = payload.origin.strip()
    db.commit()
    return {"origin": trip.origin}


@router.get("/{trip_id}/getting-there")
def getting_there_options(origin: Optional[str] = None, trip: Trip = Depends(get_owned_trip)):
    """Flights vs trains vs buses vs cab from the traveller's home city to the (first) destination, with typical
    fares and links that open each comparison site's own search. Not live prices - see app.services.getting_there."""
    start = (origin or trip.origin or "").strip()
    if len(start) < 2:
        raise HTTPException(status_code=422, detail="Tell us where you're starting from")
    try:
        return getting_there.compare(start, (trip.cities or [trip.destination])[0], trip.start_date)
    except getting_there.GettingThereError as e:
        raise HTTPException(status_code=422, detail=str(e))


# --- travelling with friends ------------------------------------------------------------------------

class CompanionsUpdate(BaseModel):
    names: List[str] = Field(default_factory=list, max_length=20)


@router.put("/{trip_id}/companions")
def set_companions(payload: CompanionsUpdate, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    trip.companions = split.clean_names(payload.names) or None
    db.commit()
    return {"people": split.people(trip)}


@router.get("/{trip_id}/split")
def split_costs(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Who paid what, everyone's fair share, and the fewest payments that settle it."""
    return split.settle(db, trip)


# --- sharing ------------------------------------------------------------------------------------

@router.post("/{trip_id}/share")
def share_trip(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """A read-only link to the plan (no budget or spending). Calling again keeps the same link."""
    if not trip.share_token:
        trip.share_token = secrets.token_urlsafe(18)
        analytics.track(db, trip.user_id, "share_created", destination=trip.destination)
        db.commit()
    return {"token": trip.share_token}


@router.delete("/{trip_id}/share", status_code=204)
def unshare_trip(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    trip.share_token = None
    db.commit()


# --- local know-how and the trip story ------------------------------------------------------------

@router.get("/{trip_id}/tips")
def trip_tips(refresh: bool = False, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Scams to avoid, fair prices, etiquette, safety, must-eat dishes and emergency numbers. Generated once."""
    try:
        if trip.tips and not refresh:
            return insights.tips(db, trip)  # already made: free
        with usage.paid(db, trip.user_id, "extra"):
            return insights.tips(db, trip, force=refresh)
    except llm.LLMUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.post("/{trip_id}/story")
def trip_story(refresh: bool = False, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """A short diary-style story of the trip from what was visited and spent. Generated once, then kept."""
    try:
        if trip.story and not refresh:
            return {"story": insights.story(db, trip)}
        with usage.paid(db, trip.user_id, "extra"):
            return {"story": insights.story(db, trip, force=refresh)}
    except llm.LLMUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))


class TripGroupInvite(BaseModel):
    usernames: List[str] = Field(default_factory=list, max_length=dm.MAX_GROUP)


@router.get("/{trip_id}/group")
def trip_group(trip: Trip = Depends(get_owned_trip), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Who's in the trip's group chat (null if there isn't one yet)."""
    return {"group": dm.trip_group_summary(db, trip.id, user.id)}


@router.post("/{trip_id}/group")
def invite_to_trip_group(payload: TripGroupInvite, trip: Trip = Depends(get_owned_trip), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Start the trip's group chat or add people to it. Members can open the plan from the chat."""
    conv = dm.open_trip_group(db, social.require_poster(db, user), trip, payload.usernames)
    db.commit()
    return {"conversation": dm.conversation(db, user.id, conv.id)}


class BuddiesToggle(BaseModel):
    open: bool


@router.put("/{trip_id}/buddies")
def set_open_to_buddies(payload: BuddiesToggle, trip: Trip = Depends(get_owned_trip), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Opt this trip in (or out) of travel-buddy discovery. Needs a traveller profile."""
    if payload.open:
        social.require_profile(db, user.id)
    trip.open_to_buddies = payload.open
    db.commit()
    return {"open_to_buddies": trip.open_to_buddies}


@router.get("/{trip_id}/buddies")
def trip_buddies(trip: Trip = Depends(get_owned_trip), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Travellers going to this trip's destination around the same dates (who opted in)."""
    from app.services import discover
    if social.my_profile(db, user.id) is None:
        return {"open_to_buddies": trip.open_to_buddies, "people": [], "needs_profile": True}
    return {"open_to_buddies": trip.open_to_buddies, "people": discover.for_trip(db, user.id, trip)}


@router.post("/{trip_id}/build/retry")
def retry_build(trip: Trip = Depends(get_owned_trip), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Plan again the parts of a long trip that couldn't be planned."""
    current = longtrip.view(trip)
    if not current or not any(s["status"] == "failed" for s in current["segments"]):
        return {"restarted": 0, "build": current}
    usage.allow(db, user.id, "plan")
    n = longtrip.retry(db, trip, longtrip.slots_of(trip), user.id)
    return {"restarted": n, "build": longtrip.view(trip)}
