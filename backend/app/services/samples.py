"""Sample trips anyone can open from the landing page, so visitors see a real plan before signing up.

Samples are ordinary shared trips owned by one dedicated account (SAMPLES_EMAIL). They are copies of
real plans the app made, so creating them costs nothing; see scripts/make_samples.py.
"""
import secrets
import uuid
from typing import List, Optional

from sqlalchemy.orm import Session

from app import config
from app.models.day import Day
from app.models.itinerary_item import ItineraryItem
from app.models.trip import Trip
from app.models.user import User
from app.security import hash_password
from app.services.itinerary_view import load_days, photo_link


def samples_user(db: Session, create: bool = False) -> Optional[User]:
    user = db.query(User).filter(User.email == config.SAMPLES_EMAIL).first()
    if user is None and create:
        # nobody can sign in as this account: the password is random and never stored anywhere
        user = User(id=uuid.uuid4(), email=config.SAMPLES_EMAIL, name="Wander", password_hash=hash_password(secrets.token_urlsafe(32)))
        db.add(user)
        db.flush()
    return user


def is_sample(db: Session, trip: Trip) -> bool:
    user = samples_user(db)
    return user is not None and trip.user_id == user.id


def copy_as_sample(db: Session, source: Trip) -> Trip:
    """A clean copy: nothing ticked off, no spending, no personal details; shared by link."""
    owner = samples_user(db, create=True)
    trip = Trip(
        id=uuid.uuid4(), user_id=owner.id, destination=source.destination, budget_total=source.budget_total,
        days_count=source.days_count, start_date=None, preferences=source.preferences, diet=source.diet,
        travellers=source.travellers or 1, cities=source.cities, status="active", share_token=secrets.token_urlsafe(18),
    )
    db.add(trip)
    db.flush()
    for day in db.query(Day).filter(Day.trip_id == source.id).order_by(Day.day_number):
        new_day = Day(id=uuid.uuid4(), trip_id=trip.id, day_number=day.day_number, date=None, city=day.city)
        db.add(new_day)
        db.flush()
        for i in db.query(ItineraryItem).filter(ItineraryItem.day_id == day.id):
            db.add(ItineraryItem(
                id=uuid.uuid4(), day_id=new_day.id, place_name=i.place_name, category=i.category,
                estimated_cost=i.estimated_cost, visited=False, order_in_day=i.order_in_day, notes=i.notes,
                time_slot=i.time_slot, place_id=i.place_id, lat=i.lat, lon=i.lon, photo_name=i.photo_name,
                photo_author=i.photo_author,
            ))
    db.flush()
    return trip


def _stays(items: List[dict], city: str) -> List[dict]:
    seen, out = set(), []
    for i in items:
        if i["category"] != "hotel" or i["place_name"] in seen:
            continue
        seen.add(i["place_name"])
        out.append({"name": i["place_name"], "city": city, "nightly": round(i["estimated_cost"]),
                    "photo": i["photo"], "photo_author": i["photo_author"] if i["photo"] else None})
    return out


def list_samples(db: Session) -> List[dict]:
    user = samples_user(db)
    if user is None:
        return []
    trips = db.query(Trip).filter(Trip.user_id == user.id, Trip.share_token.isnot(None)).order_by(Trip.created_at).all()
    out = []
    for t in trips:
        items = [i for d in load_days(db, t.id) for i in d["items"]]
        sights = [i for i in items if i["category"] == "attraction"]
        cover = next((i for i in sights if i["photo"]), None) or next((i for i in items if i["photo"]), None)
        out.append({
            "token": t.share_token,
            "destination": t.destination,
            "days_count": t.days_count,
            "travellers": t.travellers or 1,
            "estimated_total": round(sum(i["estimated_cost"] for i in items)),
            "highlights": [i["place_name"] for i in sights[:3]],
            "photo": cover["photo"] if cover else None,
            "photo_author": cover["photo_author"] if cover else None,
            # the real stay(s) in this plan, at the nightly price the plan used; photo only if Google has one
            "stays": _stays(items, t.destination),
        })
    return out
