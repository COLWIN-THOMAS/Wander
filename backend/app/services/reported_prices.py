"""Prices travellers told us ("Price wrong?" with what they actually paid), fed back into later plans.

Each report is turned into a unit price - per room-night for a stay, per person for a meal or ticket -
using the size of the group on that trip. For a place, the latest report from each person counts once,
and the price used is a blend that leans further towards what travellers paid the more people agree:

    used = w * median(paid) + (1 - w) * median(our estimate),   w = n / (n + 1)   (n = people who reported)

So one report moves the price halfway (one mistaken or mischievous report can't take over), three move it
75% of the way. Reports only count for the same area (a word in common between the destinations, or the
same Google place), so a "Hotel Sunshine" in Goa never prices one in Jaipur. Transport isn't learned:
fares depend on the route, not the place.
"""
import datetime
import logging
import statistics
import threading
import time
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

WINDOW_DAYS = 365
TTL_SECONDS = 600
LEARNED = ("hotel", "restaurant", "attraction")
_GENERIC = {"india", "the", "and", "trip", "city", "district", "state"}

_cache = {"at": 0.0, "rows": None}
_lock = threading.Lock()


def _words(text: Optional[str]) -> set:
    t = "".join(ch if ch.isalnum() else " " for ch in (text or "").lower())
    return {w for w in t.split() if len(w) > 2 and w not in _GENERIC}


def _unit(category: str, amount: float, travellers: int) -> float:
    from app.services import planner
    people = max(1, int(travellers or 1))
    return amount / (planner.rooms_for(people) if category == "hotel" else people)


def _load(db: Optional[Session] = None) -> List[dict]:
    from app.models.event import Event
    own = db is None
    if own:
        from app.database import SessionLocal
        db = SessionLocal()
    try:
        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=WINDOW_DAYS)
        found = (db.query(Event.user_id, Event.props, Event.created_at)
                 .filter(Event.name == "price_reported", Event.created_at > since).order_by(Event.created_at).all())
    finally:
        if own:
            db.close()
    rows = []
    for user_id, p, at in found:
        p = p or {}
        cat, actual, estimate = p.get("category"), p.get("actual"), p.get("estimate")
        if cat not in LEARNED or actual is None or not estimate or float(actual) <= 0:
            continue
        travellers = int(p.get("travellers") or 1)
        rows.append({"user": str(user_id), "key": _key(p.get("place")), "place_id": p.get("place_id"),
                     "area": _words(p.get("destination")), "category": cat,
                     "paid": _unit(cat, float(actual), travellers), "estimate": _unit(cat, float(estimate), travellers)})
    return rows


def _key(name: Optional[str]) -> str:
    from app.services import planner
    return planner.place_key(name or "")


def _rows() -> List[dict]:
    with _lock:
        if _cache["rows"] is not None and time.time() - _cache["at"] < TTL_SECONDS:
            return _cache["rows"]
    try:
        rows = _load()
    except Exception as e:  # noqa: BLE001 - no reports beats no plan
        log.warning("price reports unavailable: %s", e)
        rows = []
    with _lock:
        _cache.update(at=time.time(), rows=rows)
    return rows


def forget() -> None:
    """A new report arrived: read them again next time."""
    with _lock:
        _cache.update(at=0.0, rows=None)


def unit_price(name: str, category: str, destination: str, place_id: Optional[str] = None) -> Optional[float]:
    """The learned unit price for a place (per room-night for a stay, per person otherwise), or None."""
    if category not in LEARNED:
        return None
    key, area = _key(name), _words(destination)
    if not key:
        return None
    mine = [r for r in _rows() if r["category"] == category and (
        (place_id and r["place_id"] == place_id) or (r["key"] == key and r["area"] & area))]
    if not mine:
        return None
    latest: Dict[str, dict] = {}
    for r in mine:  # oldest first, so each person's latest report wins
        latest[r["user"]] = r
    n = len(latest)
    w = n / (n + 1)
    paid = statistics.median(r["paid"] for r in latest.values())
    est = statistics.median(r["estimate"] for r in latest.values())
    return round(w * paid + (1 - w) * est, -1) or None


def apply(plan, slots: dict) -> List[dict]:
    """Put learned prices on a freshly written plan (before the budget is checked). Returns what changed."""
    from app.services import planner
    people = max(1, int(slots.get("travellers") or 1))
    rooms = planner.rooms_for(people)
    changed = []
    for d in plan.days:
        where = d.city or slots.get("destination") or ""
        for it in d.items:
            unit = unit_price(it.place_name, it.category, "{} {}".format(where, slots.get("destination") or ""),
                              getattr(it, "place_id", None))
            if unit is None:
                continue
            cost = round(unit * (rooms if it.category == "hotel" else people), 2)
            if abs(cost - float(it.estimated_cost or 0)) >= 1:
                changed.append({"day": d.day_number, "place": it.place_name, "from": float(it.estimated_cost or 0), "to": cost})
                it.estimated_cost = cost
    return changed
