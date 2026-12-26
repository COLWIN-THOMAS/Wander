"""Small, targeted changes to a plan the traveller asked for: swap one stop, add one, remove one.

Everything else in the trip stays exactly as it is. Anything swapped out or removed is remembered
on the trip (skipped_places), so no later suggestion or rebuild brings it back.
"""
import uuid
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.day import Day
from app.models.itinerary_item import ItineraryItem
from app.models.trip import Trip
from app.services import dates, google_places, planner

# What one added stop may cost when the budget has room; free places are always possible.
MAX_ADDED_COST = 3000.0
EDITABLE = ("restaurant", "attraction")


class EditError(Exception):
    """The change can't be made (a past day, a visited stop, nothing suitable found)."""


def _check_editable(db: Session, trip: Trip, item: ItineraryItem) -> Day:
    day = db.get(Day, item.day_id)
    if day is None or day.trip_id != trip.id:
        raise EditError("That stop isn't part of this trip.")
    if item.visited:
        raise EditError("You've already been to {}, so it stays in your story.".format(item.place_name))
    if day.date and day.date < dates.today_ist():
        raise EditError("Day {} is already behind you, so it can't be changed.".format(day.day_number))
    return day


def _trip_names(db: Session, trip: Trip, exclude_id=None) -> list:
    q = db.query(ItineraryItem.place_name).join(Day, ItineraryItem.day_id == Day.id).filter(Day.trip_id == trip.id)
    if exclude_id is not None:
        q = q.filter(ItineraryItem.id != exclude_id)
    return [r[0] for r in q.all()] + list(trip.skipped_places or [])


def snapshot(item: ItineraryItem, day: Day) -> dict:
    """Everything needed to put a stop back exactly as it was (the "Undo" after a swap or skip)."""
    return {
        "item_id": str(item.id), "day_number": day.day_number, "place_name": item.place_name,
        "category": item.category, "estimated_cost": float(item.estimated_cost), "notes": item.notes,
        "time_slot": item.time_slot, "order_in_day": item.order_in_day, "place_id": item.place_id,
        "lat": item.lat, "lon": item.lon, "photo_name": item.photo_name, "photo_author": item.photo_author,
    }


def restore(db: Session, trip: Trip, snap: dict) -> dict:
    """Undo a swap (the stop goes back to what it was) or a skip (the stop comes back)."""
    if snap.get("category") not in EDITABLE:
        raise EditError("Only places to eat and things to do can be brought back.")
    day = db.query(Day).filter(Day.trip_id == trip.id, Day.day_number == snap["day_number"]).first()
    if day is None:
        raise EditError("This trip has no Day {} any more.".format(snap["day_number"]))
    item = None
    if snap.get("item_id"):
        item = (
            db.query(ItineraryItem)
            .join(Day, ItineraryItem.day_id == Day.id)
            .filter(Day.trip_id == trip.id, ItineraryItem.id == uuid.UUID(str(snap["item_id"])))
            .first()
        )
    if item is None:
        key = planner.place_key(snap["place_name"])
        same_day = db.query(ItineraryItem).filter(ItineraryItem.day_id == day.id).all()
        if any(planner.place_key(i.place_name) == key for i in same_day):
            return {"restored": snap["place_name"], "day_number": day.day_number}  # already back (a double tap)
        item = ItineraryItem(id=uuid.uuid4(), day_id=day.id, category=snap["category"], order_in_day=snap.get("order_in_day") or 1)
        db.add(item)
    elif item.visited:
        raise EditError("You've already been to {}, so it stays.".format(item.place_name))
    item.place_name = snap["place_name"][:200]
    item.estimated_cost = max(float(snap.get("estimated_cost") or 0), 0)
    item.notes = (snap.get("notes") or None) and str(snap["notes"])[:300]
    item.time_slot = snap.get("time_slot")
    item.place_id, item.lat, item.lon = snap.get("place_id"), snap.get("lat"), snap.get("lon")
    photo = snap.get("photo_name")
    item.photo_name = photo if photo and google_places.PHOTO_NAME_RE.match(photo) else None
    item.photo_author = (snap.get("photo_author") or None) and str(snap["photo_author"])[:200]
    key = planner.place_key(item.place_name)
    trip.skipped_places = [p for p in (trip.skipped_places or []) if planner.place_key(p) != key] or None
    db.flush()
    return {"restored": item.place_name, "day_number": day.day_number}


def swap_item(db: Session, trip: Trip, item: ItineraryItem, reason: Optional[str] = None) -> dict:
    """Replace one stop with a different real place in the same slot, at no more than its cost."""
    day = _check_editable(db, trip, item)
    if item.category not in EDITABLE:
        raise EditError("Only places to eat and things to do can be swapped here. To change your stay, use the Stays tab.")
    avoid = [item.place_name] + _trip_names(db, trip, exclude_id=item.id)
    city = day.city or trip.destination
    db.commit()  # don't hold a database connection open through the slow Google/Claude calls
    try:
        new = planner.suggest_replacement(
            city, item.category, max(float(item.estimated_cost), 300.0), avoid,
            reason=reason, diet=trip.diet, travellers=trip.travellers or 1,
        )
    except planner.ReplacementError as e:
        raise EditError("Couldn't find a good alternative this time: {}".format(e))
    old, undo = item.place_name, snapshot(item, day)
    planner.remember_skipped(trip, old)
    item.place_name = planner.tidy_name(new.place_name, city)
    item.clear_place()
    item.estimated_cost = max(new.estimated_cost, 0)
    item.notes = (new.notes or None) and new.notes.strip()[:300]
    db.flush()
    return {"old_place": old, "new_place": item.place_name, "estimated_cost": float(item.estimated_cost), "day_number": day.day_number, "undo": undo}


def remove_item(db: Session, trip: Trip, item: ItineraryItem) -> dict:
    day = _check_editable(db, trip, item)
    if item.category == "hotel":
        raise EditError("Your stay can't be removed here. To change it, use the Stays tab.")
    name, undo = item.place_name, snapshot(item, day)
    undo["item_id"] = None  # the row is deleted; undo re-creates it
    if item.category in EDITABLE:
        planner.remember_skipped(trip, name)
    db.delete(item)
    db.flush()
    return {"removed": name, "day_number": day.day_number, "undo": undo}


def add_item(db: Session, trip: Trip, day_number: int, wish: str, category: str = "attraction",
             time_slot: Optional[str] = None) -> dict:
    """Add one new stop matching what the traveller asked for ("a famous church", "street food")."""
    if category not in EDITABLE:
        raise EditError("You can add a place to eat or a thing to do.")
    if time_slot is not None and time_slot not in planner.TIME_SLOTS:
        raise EditError("time_slot must be morning, afternoon, evening or night.")
    day = db.query(Day).filter(Day.trip_id == trip.id, Day.day_number == day_number).first()
    if day is None:
        from app.services import longtrip
        raise EditError(longtrip.busy_message(trip, day_number) or "This trip has no Day {}.".format(day_number))
    if day.date and day.date < dates.today_ist():
        raise EditError("Day {} is already behind you.".format(day_number))
    planned = (
        db.query(func.coalesce(func.sum(ItineraryItem.estimated_cost), 0))
        .join(Day, ItineraryItem.day_id == Day.id)
        .filter(Day.trip_id == trip.id)
        .scalar()
    )
    room = max(float(trip.budget_total) - float(planned or 0), 0.0)
    city, avoid = day.city or trip.destination, _trip_names(db, trip)
    db.commit()  # don't hold a database connection open through the slow Google/Claude calls
    try:
        new = planner.suggest_replacement(
            city, category, min(room, MAX_ADDED_COST), avoid,
            reason="The traveller wants to ADD this to Day {}: {}".format(day_number, wish), diet=trip.diet, travellers=trip.travellers or 1,
        )
    except planner.ReplacementError as e:
        raise EditError("Couldn't find a good match this time: {}".format(e))
    last = db.query(func.max(ItineraryItem.order_in_day)).filter(ItineraryItem.day_id == day.id).scalar() or 0
    slot = time_slot or ("evening" if category == "restaurant" else "afternoon")
    item = ItineraryItem(
        id=uuid.uuid4(), day_id=day.id, place_name=planner.tidy_name(new.place_name, city), category=category,
        estimated_cost=max(new.estimated_cost, 0), order_in_day=last + 1,
        notes=(new.notes or None) and new.notes.strip()[:300], time_slot=slot,
    )
    db.add(item)
    db.flush()
    return {"added": item.place_name, "day_number": day_number, "time_slot": slot, "estimated_cost": float(item.estimated_cost)}


def owned_item(db: Session, trip: Trip, item_id) -> ItineraryItem:
    item = (
        db.query(ItineraryItem)
        .join(Day, ItineraryItem.day_id == Day.id)
        .filter(Day.trip_id == trip.id, ItineraryItem.id == item_id)
        .first()
    )
    if item is None:
        raise LookupError("No such stop in this trip")
    return item
