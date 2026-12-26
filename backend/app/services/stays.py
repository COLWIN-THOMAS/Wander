"""Stay options for a trip: a short list of real hotels whose nightly rate keeps the whole plan
inside the budget, plus switching the trip's stay to one of them.

The nightly cap is whatever the budget leaves after everything else in the plan:
    (budget - non-hotel costs - nights already started) / remaining nights
so any option shown can be picked without pushing the trip over budget.

Google Places rarely publishes hotel room rates, so each candidate's price comes from the best
source available, in order: Google's own priceRange -> one batched LLM estimate of the typical
rate -> the rate already in the plan. The source is returned with
every option so the UI can label estimates honestly.
"""
import datetime
import logging
import math
import threading
import time
from collections import Counter
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app import config
from app.models.day import Day
from app.models.itinerary_item import ItineraryItem
from app.models.trip import Trip
from app.security import sign_photo
from app.services import planner, dates, deep_links, google_places, hotel_prices, rebalance, reported_prices

log = logging.getLogger(__name__)

MAX_OPTIONS = 4
MAX_PHOTOS = 5
MIN_RATING = 3.6
_CACHE_TTL_SECONDS = 1800
_cache: Dict[Tuple, Tuple[float, dict]] = {}
_lock = threading.Lock()


class NoNightsError(Exception):
    """The remaining plan has no nights to stay anywhere (e.g. a day trip, or every night has passed)."""


def _remaining_hotels(db: Session, trip: Trip, city: Optional[str] = None) -> Tuple[List[ItineraryItem], float, int]:
    """(open hotel nights - in `city` on multi-city trips, total of everything else that's fixed, first open day).
    Fixed costs include the other cities' hotels, so a cap for one city never eats another city's share."""
    locked = rebalance.started_through(db, trip)
    rows = (
        db.query(ItineraryItem, Day.day_number, Day.city)
        .join(Day, ItineraryItem.day_id == Day.id)
        .filter(Day.trip_id == trip.id)
        .all()
    )
    want = (city or "").strip().lower()

    def is_open(i, n, c):
        return i.category == "hotel" and n > locked and (not want or (c or "").strip().lower() == want)

    open_hotels = [i for i, n, c in rows if is_open(i, n, c)]
    fixed = sum(float(i.estimated_cost) for i, n, c in rows if not is_open(i, n, c))
    return open_hotels, fixed, locked + 1


def stay_city(trip: Trip, city: Optional[str]) -> Optional[str]:
    """The city to look for stays in: one of the trip's cities on multi-city trips, else None (whole trip)."""
    if not trip.cities or len(trip.cities) < 2:
        return None
    return next((c for c in trip.cities if city and c.lower() == city.strip().lower()), trip.cities[0])


def nightly_cap(db: Session, trip: Trip, city: Optional[str] = None) -> Tuple[float, int, Optional[str]]:
    hotels, fixed, _ = _remaining_hotels(db, trip, city)
    if not hotels:
        raise NoNightsError(
            "You're only in {} for the day on this plan, so there's no night to book there.".format(city) if city
            else "There are no nights left in this plan to book a stay for.")
    cap = max((float(trip.budget_total) - fixed) / len(hotels), 0.0)
    current = Counter(h.place_name for h in hotels).most_common(1)[0][0]
    return cap, len(hotels), current


def _google_range(place: dict) -> Optional[float]:
    pr = place.get("priceRange") or {}
    lo, hi = pr.get("startPrice") or {}, pr.get("endPrice") or {}
    if lo.get("currencyCode") != "INR":
        return None
    start = float(lo.get("units") or 0)
    end = float(hi.get("units") or 0) if hi.get("currencyCode") == "INR" else 0
    if start <= 0:
        return None
    return (start + end) / 2 if end > start else start


def _booking_url(name: str, trip: Trip, place: Optional[str] = None) -> str:
    checkin = trip.start_date or (dates.today_ist() + datetime.timedelta(days=30))
    nights = max(trip.days_count - 1, 1)
    checkout = checkin + datetime.timedelta(days=nights)
    people = int(trip.travellers or 1)
    link = deep_links.booking_hotels("{}, {}".format(name, place or trip.destination), checkin.isoformat(), checkout.isoformat(),
                                     people, -(-people // 2))
    url = link["web_url"]
    if config.BOOKING_AFFILIATE_ID:
        url += "&" + urlencode({"aid": config.BOOKING_AFFILIATE_ID})
    return url


def _photos(place: dict) -> List[str]:
    out = []
    for p in (place.get("photos") or [])[:MAX_PHOTOS]:
        ref = p.get("name", "")
        if google_places.PHOTO_NAME_RE.match(ref):
            out.append("/places/photo?" + urlencode(sign_photo(ref, 1600)))
    return out


def _score(place: dict) -> float:
    # Rating matters most, but a 4.6 from 3,000 guests beats a 4.9 from 12.
    return (place.get("rating") or 0) * math.log10(10 + (place.get("userRatingCount") or 0))


def options(db: Session, trip: Trip, city: Optional[str] = None) -> dict:
    city = stay_city(trip, city)
    place = city or trip.destination
    cap, nights, current = nightly_cap(db, trip, city)
    rooms = planner.rooms_for(trip.travellers)
    cap = cap / rooms  # what one room may cost a night
    key = (str(trip.id), round(cap), current, place)
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < _CACHE_TTL_SECONDS:
            return hit[1]

    candidates: Dict[str, dict] = {}
    searches = ([None] + (["budget hotels"] if cap < 3500 else []) + (["guest houses and homestays"] if cap < 1800 else [])
                + (["hostels"] if cap < 1500 else []))
    for term in searches:
        try:
            for p in google_places.search_places(place, "hotel", query_term=term):
                if p.get("id"):
                    candidates.setdefault(p["id"], p)
        except google_places.PlacesError as e:
            log.warning("stay search failed (%s): %s", term or "hotels", e)
    pool = sorted(
        (p for p in candidates.values() if (p.get("rating") or 0) >= MIN_RATING or p.get("id") == trip.stay_place_id),
        key=_score, reverse=True,
    )[:14]

    current_key = (current or "").strip().lower()
    current_cost = None
    hotels, _, _ = _remaining_hotels(db, trip, city)
    if hotels:
        current_cost = float(hotels[0].estimated_cost) / rooms

    priced: Dict[str, Tuple[float, str]] = {}
    unpriced: List[dict] = []
    for p in pool:
        name = (p.get("displayName") or {}).get("text", "")
        g = _google_range(p)
        if g:
            priced[p["id"]] = (g, "google")
        else:
            unpriced.append(p)
    season = trip.start_date.strftime("%B") if trip.start_date else "typical season"
    estimates = hotel_prices.estimate(place, unpriced, season)
    for p in unpriced:
        name = (p.get("displayName") or {}).get("text", "").strip().lower()
        if estimates.get(name):
            priced[p["id"]] = (estimates[name], "estimate")
        elif name == current_key and current_cost is not None:
            priced[p["id"]] = (current_cost, "plan")
    for p in pool:  # what travellers actually paid beats any estimate (Google's own price range stays first)
        if priced.get(p["id"], (0, ""))[1] == "google":
            continue
        learned = reported_prices.unit_price((p.get("displayName") or {}).get("text", ""), "hotel", place, p.get("id"))
        if learned:
            priced[p["id"]] = (learned, "reported")

    def is_current(p):
        return p["id"] == trip.stay_place_id or (p.get("displayName") or {}).get("text", "").strip().lower() == current_key

    chosen = [p for p in pool if p["id"] in priced and (priced[p["id"]][0] <= cap or is_current(p))]
    chosen.sort(key=lambda p: (not is_current(p), -_score(p)))
    chosen = chosen[:MAX_OPTIONS]
    # never an empty list: when too few fit, show the nearest ones just above, clearly marked as over
    if len(chosen) < 3:
        near = sorted((p for p in pool if p["id"] in priced and p not in chosen and priced[p["id"]][0] <= max(cap * 4, cap + 1500)),
                      key=lambda p: priced[p["id"]][0])
        chosen += near[: 3 - len(chosen)]

    result = {
        "city": city,
        "cities": trip.cities if city else None,
        "nightly_budget": round(cap),
        "nights": nights,
        "rooms": rooms,
        "current_stay": current,
        "selected_place_id": trip.stay_place_id,
        "options": [
            {
                "id": p["id"],
                "name": (p.get("displayName") or {}).get("text", "Unknown"),
                "rating": p.get("rating"),
                "rating_count": p.get("userRatingCount"),
                "address": p.get("formattedAddress"),
                "nightly_price": round(priced[p["id"]][0]),
                "price_source": priced[p["id"]][1],
                "photos": _photos(p),
                "booking_url": _booking_url((p.get("displayName") or {}).get("text", ""), trip, place),
                "is_current": is_current(p),
                # what picking it adds to the trip, for stays above what the budget leaves (0 = fits)
                "over_budget_by": 0 if is_current(p) else max(0, round((priced[p["id"]][0] - cap) * rooms * nights)),
            }
            for p in chosen
        ],
    }
    # the stay in the plan isn't in Google's results: still show it, so the tab is never blank
    if current and not any(o["is_current"] for o in result["options"]) and current_cost is not None:
        result["options"].insert(0, {
            "id": None, "name": current, "rating": None, "rating_count": None, "address": None,
            "nightly_price": round(current_cost), "price_source": "plan", "photos": [],
            "booking_url": _booking_url(current, trip, place), "is_current": True, "over_budget_by": 0,
        })
    with _lock:
        if len(_cache) > 200:
            _cache.clear()
        _cache[key] = (now, result)
    return result


def select(db: Session, trip: Trip, place_id: str, name: str, nightly_price: float, city: Optional[str] = None) -> int:
    """Puts this stay on every night (in `city`, on multi-city trips) that hasn't started yet. Returns nights changed."""
    hotels, _, _ = _remaining_hotels(db, trip, stay_city(trip, city))
    if not hotels:
        raise NoNightsError("There are no nights left in this plan to book a stay for.")
    rooms = planner.rooms_for(trip.travellers)
    for h in hotels:
        h.place_name = name.strip()[:200]
        h.clear_place()
        h.estimated_cost = max(nightly_price, 0) * rooms
        h.notes = "{} rooms at about Rs {:.0f} a night each".format(rooms, nightly_price) if rooms > 1 else None
    if not trip.cities or len(trip.cities) < 2:
        trip.stay_place_id = place_id
    with _lock:
        for k in [k for k in _cache if k[0] == str(trip.id)]:
            _cache.pop(k, None)
    db.flush()
    return len(hotels)
