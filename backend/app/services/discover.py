"""Travel buddies: who else is going where you're going, around when you're going.

Only trips their owner opted in (trips.open_to_buddies) are ever shown, and only the destination,
dates, length and group size - never the budget, the plan or the spending. People need a profile to
appear; blocked people (either way) and suspended accounts never do."""
import datetime
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.social import Profile
from app.models.trip import Trip
from app.models.user import User
from app.services import dates, social

WINDOW_DAYS = 10  # "around the same time": trips overlapping your dates, give or take this much


def _card(db: Session, me, trip: Trip, p: Profile) -> dict:
    return {
        "person": social.profile_card(p),
        "trip": {"destination": trip.destination, "start_date": trip.start_date, "days_count": trip.days_count,
                 "end_date": dates.end_date(trip.start_date, trip.days_count), "travellers": trip.travellers or 1},
        "follows_you": social.follow_status(db, p.user_id, me) == "accepted",
    }


def _query(db: Session, me, place: str):
    place = (place or "").strip()
    if len(place) < 2:
        raise HTTPException(status_code=422, detail="Tell us where you're going.")
    like = "%" + place.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    hidden = social._blocked_ids(db, me)
    q = (db.query(Trip, Profile)
         .join(Profile, Profile.user_id == Trip.user_id)
         .join(User, User.id == Trip.user_id)
         .filter(Trip.open_to_buddies.is_(True), Trip.user_id != me, User.banned_at.is_(None),
                 or_(func.lower(Trip.destination).like(like, escape="\\"),
                     func.lower(func.array_to_string(Trip.cities, " ")).like(like, escape="\\"))))
    if hidden:
        q = q.filter(Trip.user_id.notin_(hidden))
    return q


def search(db: Session, me, place: str, month: Optional[str] = None, limit: int = 40) -> List[dict]:
    """People going to `place` - in `month` ("2026-12") when given, else any upcoming dates."""
    q = _query(db, me, place)
    today = dates.today_ist()
    if month:
        try:
            first = datetime.date.fromisoformat(month + "-01")
        except ValueError:
            raise HTTPException(status_code=422, detail="Pick a month like 2026-12.")
        nxt = (first.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
        q = q.filter(Trip.start_date.isnot(None), Trip.start_date < nxt,
                     Trip.start_date + Trip.days_count > first)
    else:
        q = q.filter(or_(Trip.start_date.is_(None), Trip.start_date + Trip.days_count >= today))
    rows = q.order_by(Trip.start_date.asc().nullslast()).limit(limit * 2).all()
    seen, out = set(), []
    for trip, p in rows:  # one card per person: their soonest matching trip
        if p.user_id in seen:
            continue
        seen.add(p.user_id)
        out.append(_card(db, me, trip, p))
    return out[:limit]


def for_trip(db: Session, me, trip: Trip, limit: int = 20) -> List[dict]:
    """People going to this trip's destination around its dates (any dates, if it has none)."""
    q = _query(db, me, trip.destination)
    if trip.start_date:
        lo = trip.start_date - datetime.timedelta(days=WINDOW_DAYS)
        hi = trip.start_date + datetime.timedelta(days=trip.days_count + WINDOW_DAYS)
        q = q.filter(Trip.start_date.isnot(None), Trip.start_date < hi, Trip.start_date + Trip.days_count > lo)
    rows = q.order_by(Trip.start_date.asc().nullslast()).limit(limit * 2).all()
    seen, out = set(), []
    for t, p in rows:
        if p.user_id not in seen:
            seen.add(p.user_id)
            out.append(_card(db, me, t, p))
    return out[:limit]
