"""Links each stop in a trip to the real Google place behind it: id, coordinates and one photo.

That's what puts photos on the trip page and pins on the day map. A stop is looked up once:
- first against searches the planner just ran (still in the short-lived cache, so free),
- otherwise with one text search for "<stop> in <city>", accepted only if the names agree.
Stops we can't place reliably are marked "" and simply show without a photo or pin.
"""
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.day import Day
from app.models.itinerary_item import ItineraryItem
from app.models.trip import Trip
from app.services import google_places, planner

log = logging.getLogger(__name__)

MAX_SEARCHES = 40  # per call, so one very long trip can't run up a big bill in one go


def _words(name: str, city: Optional[str]) -> set:
    return set(planner.place_key(name, city).split())


def same_place(stop: str, found: str, city: Optional[str]) -> bool:
    """Loose but safe: most of the shorter name's words must appear in the other
    ("Hawa Mahal" ~ "Hawa Mahal Palace", but "City Palace" !~ "Jal Mahal")."""
    a, b = _words(stop, city), _words(found, city)
    if not a or not b:
        return False
    shorter = min(len(a), len(b))
    return len(a & b) >= max(1, (shorter + 1) // 2) and len(a & b) / shorter >= 0.6


def _name(p: dict) -> str:
    return (p.get("displayName") or {}).get("text", "")


def _pick(stop: str, city: Optional[str], places: List[dict]) -> Optional[dict]:
    key = planner.place_key(stop, city)
    exact = next((p for p in places if planner.place_key(_name(p), city) == key), None)
    return exact or next((p for p in places if same_place(stop, _name(p), city)), None)


def best_photo(photos: List[dict]) -> Optional[dict]:
    """Prefer a big landscape photo from a visitor: small ~600px images are often stock previews
    with a watermark, and tall portrait shots crop badly into a thumbnail."""
    usable = [p for p in photos[:10] if google_places.PHOTO_NAME_RE.match(p.get("name", ""))]

    def size(p):
        return p.get("widthPx") or 0, p.get("heightPx") or 0

    for ok in (lambda w, h: w >= 1200 and w >= h, lambda w, h: w >= 1000, lambda w, h: True):
        hit = next((p for p in usable if ok(*size(p))), None)
        if hit:
            return hit
    return None


def author_of(photo: dict) -> Optional[str]:
    names = [a.get("displayName") for a in photo.get("authorAttributions") or [] if a.get("displayName")]
    return ", ".join(names)[:200] or None


def _apply(item: ItineraryItem, place: Optional[dict]) -> None:
    if not place:
        item.place_id = ""
        return
    loc = place.get("location") or {}
    item.place_id = (place.get("id") or "")[:300]
    item.lat, item.lon = loc.get("latitude"), loc.get("longitude")
    photo = best_photo(place.get("photos") or [])
    item.photo_name = photo and photo["name"]
    item.photo_author = photo and author_of(photo)


_FAILED = object()


def _search(stop: str, city: str, category: str):
    try:
        return _pick(stop, city, google_places.search_places(city, category, query_term=stop))
    except google_places.PlacesError as e:
        log.warning("couldn't locate %r: %s", stop, e)
        return _FAILED


def locate_trip(db: Session, trip: Trip) -> int:
    """Finds the place for every stop not looked up yet. Returns how many were found. Commits."""
    rows = (
        db.query(ItineraryItem, Day.city)
        .join(Day, ItineraryItem.day_id == Day.id)
        .filter(Day.trip_id == trip.id, ItineraryItem.place_id.is_(None), ItineraryItem.category != "transport")
        .all()
    )
    if not rows:
        return 0
    recent = google_places.recent_search_results()
    found: Dict[uuid.UUID, Optional[dict]] = {}
    pending = []
    for item, city in rows:
        city = city or trip.destination
        hit = _pick(item.place_name, city, recent)
        if hit:
            found[item.id] = hit
        else:
            pending.append((item.id, item.place_name, city, item.category))

    pending = pending[:MAX_SEARCHES]
    if pending:
        db.commit()  # don't hold a database connection open through the Google calls
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda p: _search(p[1], p[2], p[3]), pending))
        for (item_id, *_), place in zip(pending, results):
            if place is not _FAILED:  # a Google hiccup: leave it unlooked-up so it's tried again later
                found[item_id] = place

    if not found:
        return 0
    items = db.query(ItineraryItem).filter(ItineraryItem.id.in_(list(found))).all()
    for item in items:
        if item.place_id is None:  # not changed by someone else in the meantime
            _apply(item, found[item.id])
    db.commit()
    return sum(1 for i in items if i.place_id)
