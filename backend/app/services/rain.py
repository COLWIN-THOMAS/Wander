"""Rain-aware days: spot days where rain is likely and the plan is mostly outdoors, and swap those
outdoor stops for indoor ones on request."""
import logging
import re
from typing import Dict, List

from sqlalchemy.orm import Session

from app.models.day import Day
from app.models.itinerary_item import ItineraryItem
from app.models.trip import Trip
from app.services import planner, rebalance, weather

log = logging.getLogger(__name__)

RAIN_THRESHOLD = 60  # % chance of precipitation that day
MAX_SWAPS = 3

# Names that almost always mean "out in the open". A name-based guess, so it errs on the side of
# missing some outdoor places rather than flagging museums.
OUTDOOR = re.compile(
    r"\b(beach|fort|lake|park|garden|gardens|trek|trail|hike|waterfall|falls|viewpoint|view point|point|peak|hill|hills|"
    r"ghat|ghats|sanctuary|safari|national park|reserve|boat|boating|cruise|island|valley|dam|river|rafting|"
    r"paragliding|camp|camping|desert|dunes|zipline|bungee|cliff|sunset|sunrise|promenade|street walk|walking tour)\b",
    re.I,
)


def is_outdoor(name: str) -> bool:
    return bool(OUTDOOR.search(name or ""))


def _forecasts(trip: Trip, days: List[Day]) -> Dict[int, dict]:
    """day_number -> forecast entry, looked up in each day's own city on multi-city trips."""
    out: Dict[int, dict] = {}
    by_city: Dict[str, List[int]] = {}
    for d in days:
        by_city.setdefault(d.city or trip.destination, []).append(d.day_number)
    for city, numbers in by_city.items():
        try:
            fc = weather.forecast_for(city, trip.days_count, start_date=trip.start_date)
        except weather.WeatherError:
            continue
        for e in fc["days"]:
            if e["day_number"] in numbers:
                out[e["day_number"]] = e
    return out


def risks(db: Session, trip: Trip) -> List[dict]:
    days = db.query(Day).filter(Day.trip_id == trip.id).order_by(Day.day_number).all()
    if not days:
        return []
    forecasts = _forecasts(trip, days)
    locked = rebalance.started_through(db, trip)
    out = []
    for d in days:
        fc = forecasts.get(d.day_number)
        if not fc or fc["precipitation_probability"] < RAIN_THRESHOLD or d.day_number <= locked:
            continue
        items = (
            db.query(ItineraryItem)
            .filter(ItineraryItem.day_id == d.id, ItineraryItem.category == "attraction", ItineraryItem.visited.is_(False))
            .all()
        )
        outdoor = [i.place_name for i in items if is_outdoor(i.place_name)]
        if outdoor:
            out.append({
                "day_number": d.day_number,
                "probability": fc["precipitation_probability"],
                "condition": fc["condition"],
                "outdoor_items": outdoor,
            })
    return out


def swap_day(db: Session, trip: Trip, day_number: int) -> List[dict]:
    """Replace up to MAX_SWAPS outdoor attractions on that day with indoor ones. Caller commits."""
    day = db.query(Day).filter(Day.trip_id == trip.id, Day.day_number == day_number).first()
    if day is None:
        from app.services import longtrip
        raise ValueError(longtrip.busy_message(trip, day_number) or "No day {} in this trip".format(day_number))
    if day_number <= rebalance.started_through(db, trip):
        raise ValueError("Day {} has already started".format(day_number))
    items = (
        db.query(ItineraryItem)
        .filter(ItineraryItem.day_id == day.id, ItineraryItem.category == "attraction", ItineraryItem.visited.is_(False))
        .order_by(ItineraryItem.order_in_day)
        .all()
    )
    targets = [i for i in items if is_outdoor(i.place_name)][:MAX_SWAPS]
    if not targets:
        return []
    all_names = [
        i.place_name for i in db.query(ItineraryItem).join(Day, ItineraryItem.day_id == Day.id).filter(Day.trip_id == trip.id).all()
    ] + list(trip.skipped_places or [])
    city = day.city or trip.destination
    db.commit()  # don't hold a database connection open through the slow Google/Claude calls
    swapped = []
    for item in targets:
        try:
            new = planner.suggest_replacement(
                city, "attraction", max(float(item.estimated_cost), 300.0), all_names,
                reason="Rain is forecast that day, so this must be an INDOOR place: a museum, gallery, palace "
                       "interior, covered market, temple, workshop, cafe or similar.",
                diet=trip.diet, travellers=trip.travellers or 1,
            )
        except Exception as e:  # one failed swap shouldn't undo the others - but say why it was skipped
            log.warning("rain swap skipped %r: %s: %s", item.place_name, type(e).__name__, e)
            continue
        swapped.append({"old_place": item.place_name, "new_place": new.place_name, "estimated_cost": new.estimated_cost})
        all_names.append(new.place_name)
        item.place_name = new.place_name.strip()[:200]
        item.clear_place()
        item.estimated_cost = max(new.estimated_cost, 0)
        item.notes = (new.notes or None) and new.notes.strip()[:300]
        db.commit()  # keep each swap and free the connection before the next slow lookup
    db.flush()
    return swapped
