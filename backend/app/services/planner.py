"""Itinerary generation: real place candidates -> structured LLM plan -> validated -> persisted."""
import json
import re
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
import logging
import uuid
from typing import Dict, List, Literal, Optional, Tuple

import anthropic
import httpx
from pydantic import BaseModel, PrivateAttr
from sqlalchemy.orm import Session

from app import config
from app.models.day import Day
from app.models.itinerary_item import ItineraryItem
from app.models.trip import Trip
from app.services import dates, google_places, hotel_prices as hotel_rates, llm, opening_hours, progress, reported_prices
from app.services.route_optimizer import Place, order_day

log = logging.getLogger(__name__)

class PlanError(Exception):
    """The planner could not produce a valid plan for these constraints. `cheapest` is what the
    leanest plan we could make costs, when the only problem left was the budget."""

    def __init__(self, message: str = "", cheapest: Optional[float] = None, public: bool = False):
        super().__init__(message)
        self.cheapest = cheapest
        self.public = public  # the message is written for people and can be shown as is


class ReplacementError(Exception):
    """Could not suggest a valid single-item replacement for one itinerary slot."""


TimeSlot = Literal["morning", "afternoon", "evening", "night"]
TIME_SLOTS = ("morning", "afternoon", "evening", "night")


class PlannedItem(BaseModel):
    place_name: str
    category: Literal["hotel", "restaurant", "attraction", "transport"]
    estimated_cost: float
    notes: Optional[str] = None
    time_slot: Optional[TimeSlot] = None


class PlannedDay(BaseModel):
    day_number: int
    city: Optional[str] = None
    items: List[PlannedItem]


class ItineraryPlan(BaseModel):
    # what the final checks found and fixed (not part of what the model writes): [{"day", "place", "problem", "fix"}]
    _checks: list = PrivateAttr(default_factory=list)
    days: List[PlannedDay]


PLANNER_SYSTEM = """You are an expert budget travel planner for India. Build a realistic day-by-day itinerary.

Hard constraints:
- Exactly {days} days, numbered 1..{days}.
- The SUM of every item's estimated_cost across the whole trip must be at most {budget} rupees. Aim for 85-95% of the budget and never exceed it.
- Costs are in Indian rupees for the WHOLE GROUP of `travellers` people: a meal or ticket costs its per-person price times the number of people, and a "hotel" item is the nightly room rate times `rooms` (rooms needed for the group). Write the hotel's room rate in its notes when there is more than one room.
{spend_rule}
- Each day has 4-7 items in this chronological shape: breakfast ("restaurant") -> an activity/attraction -> lunch ("restaurant") -> another activity/attraction if the day and budget allow it -> dinner ("restaurant"), plus a "transport" item if local transport is needed between stops, and a place to sleep as "hotel" (the nightly rate) {stay_rule}. EVERY day must include at least one real "attraction" item - never a day made up of only meals, transport and the hotel. Spread sightseeing evenly across every day of the trip, not stacked onto just one or two days while the rest are only food.
- Prefer real places from the candidate lists; you may add other well-known real places. Use realistic prices; free attractions cost 0.
- Every restaurant and attraction must be DIFFERENT from every other day - do not reuse the same named restaurant or attraction twice anywhere in the trip, even if it's the highest-rated candidate. The hotel may repeat every night (it's the same stay), and a generic local-transport line item may repeat too.
- Must-sees: include the destination's iconic sights - the places almost every visitor goes to - spread across the trip. Where the place is known for famous temples, churches, mosques, gurudwaras, dargahs or monasteries (e.g. the Golden Temple in Amritsar, Bom Jesus Basilica in Goa, Kashi Vishwanath in Varanasi), include the most famous one or two even if the traveller didn't ask for religious sites, and note dress code or timings in notes.
- Never include anything from the do_not_include list - the traveller has already done it or said no to it. Avoid alternative spellings of the same place too (e.g. Amer Fort / Amber Fort).
- Tailor the plan to the traveller's preferences and keep each day geographically sensible and distinct from the other days - avoid sending the traveller back to the same neighbourhood repeatedly.
- If a preference names or implies a specific kind of activity (e.g. "adventure" -> paragliding, scuba diving, trekking, a hot-air-balloon ride, ATV/jeep rides, water sports; "nightlife" -> clubs, beach parties; "wellness" -> spas, yoga), include at least one real matching activity when the budget allows it and a real one exists at the destination - do not default to generic sightseeing (viewpoints, nature walks, museums) when the traveller asked for something more specific. A higher budget should visibly buy more of what they actually asked for, not just more of the same generic stops.
- If a travel_start_date is given, day 1 is that date: account for season, weather and typical closures on those weekdays.
- time_slot: every item gets one of "morning" (about 7-11am: the day's stay, breakfast, early sights), "afternoon" (12-4pm: lunch, main sights), "evening" (5-8pm: sunset spots, markets, snacks) or "night" (8pm on: dinner, night markets and night activities only). The "hotel" item always goes in "morning", listed first: it's the traveller's base for the day. List items in chronological order. Every day except possibly a short last day has something in morning, afternoon AND evening.
- Hotel costs: use the typical nightly rate given in the candidate list; only choose a hotel whose rate fits the budget alongside everything else.
- Stay: use the SAME hotel every night of the trip. Only switch to a different hotel when the route genuinely moves to another town too far to commute from the first stay, or the traveller asked for it.
- Diet: if diet is "veg", every restaurant must be pure-vegetarian or famous for its vegetarian food, and food tips must be vegetarian. If "non_veg", feel free to include the region's signature meat and seafood dishes. Otherwise mix both.
- Food notes: for restaurants, name the dish the place or region is famous for (matching the diet) - e.g. "Try the laal maas" or "Order the dal baati churma".
- Getting around: at most one local "transport" item a day, named for how the traveller will really move that day
  (e.g. "Auto-rickshaws around the old city", "Metro and e-rickshaws", "Shared autos and city bus", "App cab to Amber Fort and back")
  with the day's total fare, and time_slot "morning" (it covers the whole day). On a shoestring or value trip prefer
  walking, buses, shared autos, e-rickshaws and metro over taxis. Never put a transport item on its own in an evening.
- Opening hours: candidates show their hours ("hours 9:00-17:30, closed Mon"). Put every place in a part of the day
  when it is open on that date's weekday - forts, palaces, museums and most sights close by 5-6pm, so they go in the
  morning or afternoon, never the evening or night. Night is only for dinner, night markets and places open late.
  Every morning, afternoon and evening has a place to see or do, plus the meal that belongs there.
- Evenings are for experiences: every evening has a real place - a sunset point, an aarti, a lit-up fort, a bazaar, a
  street-food lane, a lakeside or ghat walk - never only transport or nothing.
- notes: at most one short practical tip per item, or null. Each note stands alone: never refer to other days or
  items ("again", "like day 1"), never hedge on the traveller's choices ("if it's a non-veg day"), and match their diet.{multi_city}"""

MULTI_CITY_RULES = """
- Multi-city trip. Visit these places in this order: {cities}. Set every day's "city" to exactly one of these names.
  Give each place a sensible number of days (more for bigger places), never go back to an earlier place, and use every place at least once.
- On a day you move to the next place, start with a "transport" item in the morning for the journey (train, bus or cab with a realistic fare), then continue the day in the new place.
- Stay: the same hotel for consecutive nights in one place; switch hotel only when the city changes. Use candidate places from the right city's list."""


def trip_cities(slots: dict) -> List[str]:
    cities = [c.strip() for c in (slots.get("cities") or []) if c and c.strip()]
    return cities or [slots["destination"]]


MUST_SEE_TERM = "famous temples churches mosques and must-see landmarks"

_GENERIC_WORDS = {"the", "a", "of", "and", "sri", "shri", "shree"}


def place_key(name: str, city: Optional[str] = None) -> str:
    """A loose identity for a place name so trivial variations count as the same place:
    "Hawa Mahal, Jaipur", "The Hawa Mahal" and "hawa-mahal" all map to "hawa mahal"."""
    n = (name or "").lower().split(",")[0]
    n = n.replace("amber", "amer")
    words = [w for w in "".join(ch if ch.isalnum() else " " for ch in n).split() if w not in _GENERIC_WORDS]
    if city:
        words = [w for w in words if w != city.lower()] or words
    return " ".join(words)


def tidy_name(name: str, city: Optional[str] = None) -> str:
    """Display-friendly place name: "THIKANA MANDIR SRI GOVINDDEVJI , JAIPUR" -> "Thikana Mandir Sri Govinddevji"."""
    n = " ".join((name or "").split()).replace(" ,", ",").strip(" ,-")
    if city and "," in n and n.rsplit(",", 1)[1].strip().lower() == city.strip().lower():
        n = n.rsplit(",", 1)[0].strip()
    letters = [c for c in n if c.isalpha()]
    if len(letters) > 4 and all(c.isupper() for c in letters):
        n = " ".join(w if len(w) <= 3 and w.isupper() and w in ("ITC", "MTR", "YMCA") else w.capitalize() for w in n.split())
    return n[:200] or (name or "").strip()[:200]


def trip_avoid(db: Session, trip: Trip, before_day: Optional[int] = None) -> List[str]:
    """Places a new plan for this trip must not suggest: everything the traveller swapped out, plus
    the restaurants and sights on days that are staying as they are (days before `before_day`)."""
    avoid = list(trip.skipped_places or [])
    if before_day and before_day > 1:
        rows = (
            db.query(ItineraryItem.place_name)
            .join(Day, ItineraryItem.day_id == Day.id)
            .filter(Day.trip_id == trip.id, Day.day_number < before_day, ItineraryItem.category.in_(("restaurant", "attraction")))
            .all()
        )
        avoid += [r[0] for r in rows]
    seen, out = set(), []
    for a in avoid:
        if place_key(a) and place_key(a) not in seen:
            seen.add(place_key(a))
            out.append(a)
    return out


def remember_skipped(trip: Trip, name: str) -> None:
    if not name:
        return
    current = list(trip.skipped_places or [])
    if place_key(name) not in {place_key(x) for x in current}:
        trip.skipped_places = (current + [name.strip()[:200]])[-60:]


# Share of the budget a stay may take per night (the rest is food, sights and getting around).
STAY_SHARE = 0.45


def rooms_for(travellers) -> int:
    """Rooms a group needs: two people share a room."""
    return max(1, -(-int(travellers or 1) // 2))


def nightly_cap(slots: dict) -> Optional[float]:
    """The most ONE ROOM can cost per night and still leave room for everything else on the trip."""
    days = int(slots.get("days_count") or 1)
    # no hotel on the trip's last day - but a part of a longer trip sleeps there every night
    nights = days if slots.get("final_segment") is False else max(days - 1, 0)
    if not nights or not slots.get("budget_total"):
        return None
    return float(round(float(slots["budget_total"]) * STAY_SHARE / nights / rooms_for(slots.get("travellers")), -2))


# What a trip costs per person per day decides how the planner spends. Below the floor not even a
# hostel bed, street food and buses fit, so we say so up front instead of paying for a plan that fails.
SHOESTRING_PPD = 1800
AIM = 0.95          # how much of the budget a plan should use
UNDER = 0.85        # below this a plan wastes the traveller's money: retry with feedback
TOP_UP = 0.92       # below this, upgrade the stay ourselves first (free)
VALUE_PPD = 3500
FLOOR_NIGHT_PP = 450   # a hostel bed / dharamshala
FLOOR_DAY_PP = 450     # street food, buses or shared autos, a free sight


def per_person_per_day(slots: dict) -> float:
    days = max(int(slots.get("days_count") or 1), 1)
    return float(slots.get("budget_total") or 0) / max(int(slots.get("travellers") or 1), 1) / days


def budget_style(slots: dict) -> str:
    ppd = per_person_per_day(slots)
    return "shoestring" if ppd < SHOESTRING_PPD else "value" if ppd < VALUE_PPD else "comfort"


def minimum_budget(slots: dict) -> int:
    """The least a real trip can cost: hostel beds, street food, buses and free sights (rounded up to 500)."""
    days = max(int(slots.get("days_count") or 1), 1)
    people = max(int(slots.get("travellers") or 1), 1)
    raw = people * (max(days - 1, 0) * FLOOR_NIGHT_PP + days * FLOOR_DAY_PP)
    return int(-(-raw // 500) * 500)


SPEND_RULES = {
    "shoestring": """- SHOESTRING TRIP (about Rs {ppd:.0f} per person per day). Cover the essentials cheaply: hostel beds,
  dharamshalas or simple clean guest houses; street food, dhabas and local thali places; buses, shared autos, e-rickshaws,
  metro and walking (no private cabs for sightseeing); free sights plus the ticketed must-sees at Indian-resident rates.
  Then USE what's left: the plan should total close to aim_to_spend_rupees (about 95% of the budget), so spend any
  spare money on what improves the trip - a private room over a dorm, a well-loved local restaurant, a cheap paid
  experience (a boat ride, a light show, a guided heritage walk).""",
    "value": """- VALUE TRIP (about Rs {ppd:.0f} per person per day). Well-rated budget or 3-star hotels and guest houses; popular
  local restaurants and street food with a special meal or two; the main ticketed must-sees at Indian-resident rates
  plus free sights; paid experiences the traveller would enjoy (boat rides, light-and-sound shows, guided walks,
  cooking classes); autos, metro and app cabs for longer hops. The plan should total close to aim_to_spend_rupees
  (about 95% of the budget) - a traveller with this budget wants it spent well, not left unused.""",
    "comfort": """- Use the money: the plan should total close to aim_to_spend_rupees (about 95% of the budget). Spend it on what
  makes the trip better - the better-rated restaurants, paid experiences (boat rides, guided walks, shows, entry
  tickets), private cabs, and a stay toward the top of the stay budget - rather than leaving it unused.""",
}


def spend_rule(slots: dict) -> str:
    return SPEND_RULES[budget_style(slots)].format(ppd=per_person_per_day(slots))


# lowercased hotel name -> the name as Google lists it, so a stay swapped in by fit_to_budget reads properly
_hotel_display: Dict[str, str] = {}
# per destination: opening hours by place key, plus candidate restaurants/sights the hours check can fall back on
_candidate_info: Dict[str, dict] = {}
FREE_SPOT = re.compile(r"\b(bazaar|bazar|market|ghat|lake|beach|viewpoint|promenade|chowk|street|square|riverfront|sunset point)\b", re.I)


def _record_candidates(destination: str, found: Dict[str, List[dict]]) -> None:
    info = {"hours": {}, "restaurants": [], "sights": []}
    for category in ("restaurant", "attraction"):
        for p in found.get(category) or []:
            name = (p.get("displayName") or {}).get("text", "").strip()
            periods = opening_hours.periods_of(p)
            if not name:
                continue
            if periods:
                info["hours"][place_key(name)] = periods
            free = category == "attraction" and bool(FREE_SPOT.search(name)) and (p.get("priceLevel") in (None, "PRICE_LEVEL_FREE"))
            entry = {"name": name, "periods": periods, "rating": p.get("rating"), "free": free}
            if category == "restaurant" and (p.get("rating") or 0) >= 4.0:
                info["restaurants"].append(entry)
            elif category == "attraction":
                info["sights"].append(entry)
    if len(_candidate_info) > 200:
        _candidate_info.clear()
    _candidate_info[destination.strip().lower()] = info


def check_opening_hours(plan: "ItineraryPlan", slots: dict) -> List[dict]:
    """Move any stop planned for a time it's closed (see services/opening_hours)."""
    hours: Dict[str, list] = {}
    rest: List[dict] = []
    sights: List[dict] = []
    for city in trip_cities(slots):
        info = _candidate_info.get(city.strip().lower()) or {}
        hours.update(info.get("hours") or {})
        rest += info.get("restaurants") or []
        sights += info.get("sights") or []
    start = slots.get("start_date")
    start_date = dates.parse_iso(start) if start and start != dates.UNDECIDED else None
    changes = opening_hours.repair(plan, hours, start_date, rest, sights)
    if changes:
        log.info("opening hours: %s", "; ".join("{place}: {fix}".format(**c) for c in changes))
    return changes


def _search(destination: str, category: str, term: Optional[str] = None) -> List[dict]:
    try:
        if term:
            return google_places.search_places(destination, category, query_term=term)
        return google_places.search_places(destination, category)
    except google_places.PlacesError as e:
        log.warning("candidate search failed for %s %r: %s", category, term, e)
        return []


def _merge(lists: List[List[dict]]) -> List[dict]:
    seen, merged = set(), []
    for places in lists:
        for p in places:
            pid = p.get("id") or p.get("displayName", {}).get("text")
            if pid and pid not in seen:
                seen.add(pid)
                merged.append(p)
    return merged


def _attraction_candidates(destination: str, preferences: List[str]) -> List[dict]:
    """The generic "tourist attractions in X" search is dominated by whatever Google ranks
    highest for that broad term - usually nature spots, viewpoints and cultural sites - and never
    reflects what the traveller actually said they're into. A stated interest like "adventure" or
    "nightlife" needs its own search (e.g. "adventure in Goa") or things like paragliding or a
    hot-air-balloon operator simply never appear in what the LLM is shown, no matter the budget.
    Famous temples, churches, mosques and landmarks often rank below parks and viewpoints, so
    they get one search of their own. Capped at 2 interest searches; all run at the same time,
    and results are merged in this order, deduped by place id."""
    terms = [None, MUST_SEE_TERM] + [t.strip() for t in (preferences or [])[:2] if t and t.strip()]
    with ThreadPoolExecutor(max_workers=len(terms)) as pool:
        results = list(pool.map(lambda t: _search(destination, "attraction", t), terms))
    for p in results[1][:6]:
        p["_must_see"] = True
    return _merge(results)


def _hotel_candidates(destination: str, per_category: int, cap: Optional[float]) -> Tuple[List[dict], Dict[str, float]]:
    """Stays the traveller can actually afford. Ranking hotels by rating alone surfaces only luxury
    palaces (Rs 10,000-65,000 a night in Udaipur) for a Rs 4,500-a-night budget - the planner then
    either blows the budget or burns its time working around it. So with a budget we also search
    for budget/mid-range stays, price everything, and show only what fits the nightly cap."""
    terms: List[Optional[str]] = [None]
    if cap is not None and cap < 1500:
        terms += ["hostels", "budget guest houses and dharamshalas"]
    elif cap is not None and cap < 2500:
        terms += ["budget hotels and guest houses", "hostels"]
    elif cap is not None and cap < 7000:
        terms.append("budget and mid-range hotels")
    with ThreadPoolExecutor(max_workers=len(terms)) as pool:
        found = _merge(list(pool.map(lambda t: _search(destination, "hotel", t), terms)))
    pool_ = sorted(found, key=lambda p: p.get("rating") or 0, reverse=True)[:25]
    if not pool_:
        return [], {}
    typical = hotel_rates.estimate(destination, pool_)
    if cap is None:
        return pool_[:per_category], typical

    def rate(p):
        return typical.get(p.get("displayName", {}).get("text", "").strip().lower())

    fits = [p for p in pool_ if rate(p) and rate(p) <= cap * 1.1]
    # with room in the budget, don't offer only bare-bones rooms: a Rs 3,000 room on a Rs 10,000-a-night
    # budget leaves most of the trip's money unused
    better = [p for p in fits if rate(p) >= cap * 0.4]
    if len(better) >= 3:
        fits = better
    if len(fits) < 3:  # too few: add ones just over the line, never the ones that would sink the budget
        near = sorted((p for p in pool_ if rate(p) and p not in fits and rate(p) <= cap * 1.25), key=rate)
        fits += near[: 3 - len(fits)]
    return fits[:per_category], typical


def gather_candidates(
    destination: str, per_category: int = 15, preferences: Optional[List[str]] = None, stay_cap: Optional[float] = None,
) -> Tuple[str, Dict[str, Tuple[float, float]], Dict[str, float]]:
    """Returns (candidate text for the LLM prompt, {normalized name: (lat, lon)} for route
    optimization, {normalized hotel name: typical nightly rate} for cost grounding).
    Hotels, restaurants and sights are fetched at the same time."""
    lines: List[str] = []
    coords: Dict[str, Tuple[float, float]] = {}
    hotel_prices: Dict[str, float] = {}
    progress.stage("searching", "Finding the best places in {}…".format(destination))
    with ThreadPoolExecutor(max_workers=3) as pool:
        hotels_f = pool.submit(_hotel_candidates, destination, per_category, stay_cap)
        food_f = pool.submit(_search, destination, "restaurant")
        sights_f = pool.submit(_attraction_candidates, destination, preferences)
        hotels, typical = hotels_f.result()
        found = {"hotel": hotels, "restaurant": food_f.result(), "attraction": sights_f.result()}
    _record_candidates(destination, found)
    for category in ("hotel", "restaurant", "attraction"):
        places = found[category]
        if category == "hotel":
            ranked = places
        else:
            ranked = sorted(places, key=lambda p: p.get("rating") or 0, reverse=True)[:per_category]
        # the famous temples, churches and landmarks stay on the list even if others rate higher
        ranked += [p for p in places if p.get("_must_see") and p not in ranked]
        if not ranked:
            if category == "hotel" and stay_cap is not None:
                lines.append("HOTEL: none of the stays found fit ~Rs {:.0f}/night. Use a real, clean hostel, guest house or "
                             "dharamshala you know of at or under that rate.".format(stay_cap))
            continue
        if category == "attraction":
            # Google's own order for "tourist attractions" puts the icons first (City Palace, Lake
            # Pichola); then a couple of the famous temples/churches from the must-see search
            good = [p for p in places if (p.get("rating") or 0) >= 4.0]
            famous = [p for p in good if not p.get("_must_see")][:3] + [p for p in good if p.get("_must_see")][:2]
            progress.highlights([tidy_name(p.get("displayName", {}).get("text", ""), destination) for p in famous])
        lines.append("{}:".format(category.upper()) if category != "hotel" or stay_cap is None
                     else "HOTEL (all fit the stay budget of ~Rs {:.0f}/night):".format(stay_cap))
        for p in ranked:
            name = p.get("displayName", {}).get("text", "?")
            key = name.strip().lower()
            loc = p.get("location") or {}
            if "latitude" in loc and "longitude" in loc:
                coords[key] = (loc["latitude"], loc["longitude"])

            price = (p.get("priceLevel") or "").replace("PRICE_LEVEL_", "").title() or "n/a"
            extra = ""
            if category == "hotel":
                if typical.get(key):
                    hotel_prices[key] = typical[key]
                    _hotel_display[key] = name.strip()
                    extra = ", typical rate ~Rs {:.0f}/night - use this as the estimated_cost".format(typical[key])
            if p.get("_must_see"):
                extra += ", famous must-see"
            if category != "hotel":
                hrs = opening_hours.summary(opening_hours.periods_of(p))
                if hrs:
                    extra += ", hours {}".format(hrs)
            lines.append("- {} (rating {}, price {}{})".format(name, p.get("rating", "n/a"), price, extra))
    text = "\n".join(lines) if lines else "(no candidate list available; use your own knowledge)"
    return text, coords, hotel_prices


def _apply_hotel_price_overrides(plan: ItineraryPlan, hotel_prices: Dict[str, float], rooms: int = 1) -> None:
    """Replaces the LLM's guessed nightly rate with the typical rate we looked up whenever a
    hotel item matches a candidate we have one for. Run before validate_plan, so a resulting
    budget overage still goes through the normal retry-with-feedback loop below."""
    for day in plan.days:
        for item in day.items:
            if item.category != "hotel":
                continue
            predicted = hotel_prices.get(item.place_name.strip().lower())
            if predicted is not None:
                item.estimated_cost = round(predicted * rooms, 2)


def _reorder_day_items(items: List[PlannedItem], coords: Dict[str, Tuple[float, float]]) -> List[PlannedItem]:
    """Reorders the ATTRACTION items in one day to cut backtracking, using real coordinates from
    the candidate list (app.services.route_optimizer). Restaurants keep their original relative
    order too - they're not just another stop to optimize, their sequence IS the breakfast ->
    lunch -> dinner chronology the planner laid out, and geographic reordering must never scramble
    that. Transport line-items and any place we can't geographically locate (the LLM invented it,
    or it wasn't in the candidate list) also keep their original slot; the day is left untouched
    if fewer than 3 attractions can be located at all."""
    located = [
        (idx, it) for idx, it in enumerate(items)
        if it.category not in ("transport", "restaurant") and it.place_name.strip().lower() in coords
    ]
    if len(located) < 3:
        return items

    places = []
    for _, it in located:
        lat, lon = coords[it.place_name.strip().lower()]
        places.append(Place(name=it.place_name, lat=lat, lon=lon, cost=it.estimated_cost, category=it.category))
    item_for_place_id = {id(p): it for p, (_, it) in zip(places, located)}

    hotel_place = next((p for p in places if p.category == "hotel"), None)
    if hotel_place is not None:
        rest = [p for p in places if p is not hotel_place]
        ordered_places = [hotel_place] + order_day(rest, start=hotel_place)
    else:
        ordered_places = order_day(places)

    ordered_items = [item_for_place_id[id(p)] for p in ordered_places]
    result = list(items)
    for (slot, original), new_item in zip(located, ordered_items):
        # The morning/afternoon/evening label belongs to the position in the day, not the place.
        result[slot] = new_item.model_copy(update={"time_slot": original.time_slot})
    return result


def _apply_route_optimization(plan: ItineraryPlan, coords: Dict[str, Tuple[float, float]]) -> None:
    for day in plan.days:
        day.items = _reorder_day_items(day.items, coords)


def plan_total(plan: ItineraryPlan) -> float:
    return sum(i.estimated_cost for d in plan.days for i in d.items)


def validate_plan(plan: ItineraryPlan, days_count: int, budget: float, avoid: Optional[List[str]] = None) -> List[str]:
    problems: List[str] = []
    numbers = sorted(d.day_number for d in plan.days)
    if numbers != list(range(1, days_count + 1)):
        problems.append("The plan must contain exactly days 1..{} once each.".format(days_count))
    for d in plan.days:
        if not d.items:
            problems.append("Day {} has no items.".format(d.day_number))
    no_activities = sorted(d.day_number for d in plan.days if not any(i.category == "attraction" for i in d.items))
    if no_activities:
        problems.append(
            "Day(s) {} have no attraction/activity items - every day needs at least one real "
            "activity, not just meals and transport. Add one to each.".format(
                ", ".join(str(n) for n in no_activities)
            )
        )
    if any(i.estimated_cost < 0 for d in plan.days for i in d.items):
        problems.append("Costs cannot be negative.")
    total = plan_total(plan)
    if total > budget:
        problems.append(
            "The plan totals {:.0f} rupees which exceeds the {:.0f} rupee budget by {:.0f}. Cut it: the cheapest "
            "listed stay (or a hostel/guest house), street food and local eateries, free sights instead of paid ones, "
            "buses/shared autos/walking instead of cabs.".format(total, budget, total - budget)
        )

    # The hotel is expected to repeat every night and a generic "local transport" line is fine to
    # repeat; a restaurant or attraction showing up on more than one day is a real quality bug
    # (a boring, repetitive plan), not a valid itinerary - caught here and fed back for a retry.
    # Same place twice on one day counts as well (e.g. lunch and dinner at one restaurant).
    seen_names: Dict[str, str] = {}
    repeated: List[str] = []
    for d in plan.days:
        for i in d.items:
            if i.category in ("hotel", "transport"):
                continue
            key = place_key(i.place_name, d.city)
            if key in seen_names and i.place_name not in repeated:
                repeated.append(i.place_name)
            seen_names.setdefault(key, i.place_name)
    if repeated:
        problems.append(
            "These places appear more than once - use a different real restaurant/attraction "
            "each time instead: {}.".format(", ".join(repeated))
        )
    if avoid:
        hits = sorted({i.place_name for d in plan.days for i in d.items
                       if i.category in ("restaurant", "attraction")
                       and place_key(i.place_name, d.city) in {place_key(a, d.city) for a in avoid}})
        if hits:
            problems.append("Replace these - they are on the do_not_include list: {}.".format(", ".join(hits)))
    return problems


def validate_cities(plan: ItineraryPlan, cities: List[str]) -> List[str]:
    order = {c.strip().lower(): i for i, c in enumerate(cities)}
    seen: List[int] = []
    for d in sorted(plan.days, key=lambda x: x.day_number):
        idx = order.get((d.city or "").strip().lower())
        if idx is None:
            return ["Day {} must set city to one of: {}.".format(d.day_number, ", ".join(cities))]
        seen.append(idx)
    if seen != sorted(seen):
        return ["Visit the places in this order without going back: {}.".format(" -> ".join(cities))]
    missing = [c for c, i in order.items() if i not in seen]
    if missing:
        return ["Every place needs at least one day; missing: {}.".format(", ".join(missing))]
    return []


def _planner_client(days: int = 3):
    """At low effort the plan streams steadily once it starts, but the model first thinks silently - and
    longer for longer trips (an 8-day plan can pause well over 25s). So the silence we tolerate before
    calling a connection stalled grows with the trip: 30s + 5s a day, up to 90s. Higher effort keeps
    the client's long default."""
    client = llm.get_client()
    if config.PLANNER_EFFORT == "low":
        silence = min(90.0, 30.0 + 5.0 * max(int(days or 1), 1))
        client = client.with_options(timeout=httpx.Timeout(silence, connect=10.0), max_retries=2)
    return client


def _request_plan(slots: dict, candidates: str, feedback: Optional[str], avoid: Optional[List[str]] = None) -> ItineraryPlan:
    client = _planner_client(slots.get("days_count") or 3)
    user = "<trip>{}</trip>\n<candidates>\n{}\n</candidates>".format(
        json.dumps(
            {
                "destination": slots["destination"],
                "budget_total": slots["budget_total"],
                "days_count": slots["days_count"],
                "preferences": slots.get("preferences") or [],
                "diet": slots.get("diet") or "any",
                "cities_in_order": trip_cities(slots),
                "travel_start_date": slots.get("start_date"),
                "extra_instructions": llm.wrap_user_text(slots.get("instructions") or ""),
                "do_not_include": avoid or [],
                "travellers": int(slots.get("travellers") or 1),
                "rooms": rooms_for(slots.get("travellers")),
                "budget_style": budget_style(slots),
                "budget_per_person_per_day": round(per_person_per_day(slots)),
                "aim_to_spend_rupees": round(float(slots["budget_total"]) * AIM),
            },
            ensure_ascii=False,
        ),
        candidates,
    )
    if feedback:
        user += "\n<feedback>{}</feedback>".format(feedback)

    kwargs = {}
    if "haiku" not in config.PLANNER_MODEL:
        kwargs["output_config"] = {"effort": config.PLANNER_EFFORT}

    params = dict(
        model=config.PLANNER_MODEL,
        max_tokens=32000,  # streamed, and billed only for what's written: long trips must never be cut off
        system=PLANNER_SYSTEM.format(
            days=slots["days_count"], budget="{:.0f}".format(slots["budget_total"]), spend_rule=spend_rule(slots),
            stay_rule=("on EVERY day, including the last one (this is one part of a longer trip: the traveller sleeps here every night of it)"
                       if slots.get("final_segment") is False else "on every day EXCEPT the last day"),
            multi_city=MULTI_CITY_RULES.format(cities=" -> ".join(trip_cities(slots))) if len(trip_cities(slots)) > 1 else "",
        ),
        messages=[{"role": "user", "content": user}],
        output_format=ItineraryPlan,
        **kwargs
    )
    progress.stage("writing", "Writing your days…")
    parsed = _stream_with_one_retry(client, params)
    if parsed is None:
        raise PlanError("The planner returned no usable plan")
    return parsed


def completed_days(text: str) -> List[dict]:
    """The day objects already fully written in a partly streamed plan, e.g. the text so far is
    '{"days": [{...day 1...}, {...day 2 still being writ' -> [day 1]. String-aware brace matching,
    so a "}" inside a place name or note can't fool it."""
    start = text.find("[", text.find('"days"'))
    if start < 0:
        return []
    out, depth, obj_start, in_str, escaped = [], 0, None, False, False
    for i in range(start + 1, len(text)):
        ch = text[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                obj_start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and obj_start is not None:
                try:
                    out.append(json.loads(text[obj_start:i + 1]))
                except ValueError:
                    pass
                obj_start = None
        elif ch == "]" and depth == 0:
            break
    return out


def _stream_with_one_retry(client, params: dict) -> Optional[ItineraryPlan]:
    """A connection that drops or stalls mid-stream (seen on real networks) is retried once from the
    start, rather than surfacing as a server error. Anything else fails as before."""
    for attempt in (1, 2):
        try:
            return llm.call_api(lambda: _stream_plan(client, params))
        except (llm.LLMUnavailable, httpx.TransportError) as e:
            cause = e.__cause__ if isinstance(e, llm.LLMUnavailable) else e
            dropped = isinstance(cause, (anthropic.APIConnectionError, httpx.TransportError))
            if attempt == 2 or not dropped:
                if isinstance(e, httpx.TransportError):
                    raise llm.LLMUnavailable("The AI service connection dropped. Please try again.") from e
                raise
            log.warning("plan stream dropped (%s); retrying once", type(cause).__name__)
            progress.restart_days("The connection blinked - picking up where we left off…")


def _stream_plan(client, params: dict) -> Optional[ItineraryPlan]:
    """Streams the plan so each day can be shown the moment it's written; the final message is
    still parsed and validated against ItineraryPlan exactly like a non-streamed call."""
    with client.messages.stream(**params) as stream:
        text, shown = "", 0
        for chunk in stream.text_stream:
            text += chunk
            if "}" not in chunk:
                continue
            days = completed_days(text)
            for d in days[shown:]:
                names = [it.get("place_name", "") for it in d.get("items") or [] if it.get("category") in ("attraction", "restaurant")]
                progress.day(d.get("day_number") or len(days), d.get("city"), names)
            shown = max(shown, len(days))
        final = stream.get_final_message()
        from app.services import usage
        usage.record(getattr(final, "model", params.get("model")), getattr(final, "usage", None))
        return final.parsed_output


def _per_category(slots: dict) -> int:
    # Longer trips need more distinct real candidates, or the LLM runs out of options and starts
    # repeating places across days - 3 restaurants and ~1-2 attractions a day, with headroom.
    if len(trip_cities(slots)) > 1:
        return 10
    return min(20, max(15, int(slots.get("days_count") or 1) * 3))


# Candidate searches started while the traveller is still chatting (see prefetch below).
_prefetch_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="prefetch")  # a long trip warms up to 6 bases at once
_prefetching: Dict[tuple, Tuple[float, Future]] = {}
_prefetch_lock = threading.Lock()


def _prefetch_key(city: str, slots: dict) -> tuple:
    prefs = tuple(sorted(p.strip().lower() for p in (slots.get("preferences") or [])[:2] if p))
    return city.strip().lower(), prefs, nightly_cap(slots)


def prefetch(slots: dict) -> None:
    """Start the Google searches and hotel pricing for this trip in the background as soon as we know
    where it's going, so by the time the traveller says "yes, build it" most of that work is done
    (results land in the same short-lived caches the real build reads). Never raises, never blocks."""
    if not slots.get("destination"):
        return
    now = time.time()
    with _prefetch_lock:
        for k in [k for k, (t, _) in _prefetching.items() if now - t > 600]:
            del _prefetching[k]
        for city in trip_cities(slots):
            key = _prefetch_key(city, slots)
            if key in _prefetching:
                continue
            _prefetching[key] = (now, _prefetch_pool.submit(
                _quiet_gather, city, _per_category(slots), slots.get("preferences"), nightly_cap(slots)))


def _quiet_gather(*args) -> None:
    try:
        gather_candidates(*args)
    except Exception as e:  # a warm-up must never break anything
        log.warning("candidate prefetch failed: %s", e)


def _wait_for_prefetch(slots: dict, timeout: float = 30.0) -> None:
    """If a warm-up for exactly this trip is still running, wait for it rather than search twice."""
    with _prefetch_lock:
        pending = [f for city in trip_cities(slots) for (_, f) in [_prefetching.get(_prefetch_key(city, slots), (0, None))] if f]
    for f in pending:
        try:
            f.result(timeout=timeout)
        except Exception:
            pass


def create_plan(slots: dict, attempts: int = 2, avoid: Optional[List[str]] = None) -> ItineraryPlan:
    """Generate and validate a plan; retry once with concrete feedback if it breaks a constraint.
    Hotel costs are then grounded in the typical rates we looked up, and each day's
    stops are reordered to cut backtracking, using real coordinates from the candidate list."""
    # Longer trips need more distinct real candidates, or the LLM runs out of options and starts
    # repeating places across days - 3 restaurants and ~1-2 attractions a day, with headroom.
    started = time.time()
    cities = trip_cities(slots)
    per_category = _per_category(slots)
    _wait_for_prefetch(slots)
    if len(cities) == 1:
        candidates, place_coords, hotel_prices = gather_candidates(cities[0], per_category, slots.get("preferences"), nightly_cap(slots))
    else:
        # one candidate list per city, smaller each, so the prompt stays a sensible size; all cities at once
        parts, place_coords, hotel_prices = [], {}, {}
        with ThreadPoolExecutor(max_workers=min(len(cities), 4)) as pool:
            results = list(pool.map(lambda c: gather_candidates(c, per_category, slots.get("preferences"), nightly_cap(slots)), cities))
        for city, (text, coords, prices) in zip(cities, results):
            parts.append("=== {} ===\n{}".format(city.upper(), text))
            place_coords.update(coords)
            hotel_prices.update(prices)
        candidates = "\n\n".join(parts)
    log.info("plan %s: candidates ready in %.1fs", slots.get("destination"), time.time() - started)
    budget = float(slots["budget_total"])
    rooms = rooms_for(slots.get("travellers"))
    single = len(cities) == 1

    def check(p: ItineraryPlan) -> List[str]:
        found = validate_plan(p, slots["days_count"], budget, avoid)
        return found + (validate_cities(p, cities) if not single else [])

    def finish(p: ItineraryPlan) -> ItineraryPlan:
        progress.stage("routing", "Ordering stops so you don’t zig-zag…")
        _apply_route_optimization(p, place_coords)
        _place_transport(p)
        progress.stage("routing", "Checking opening times…")
        p._checks = list(getattr(p, "_checks", [])) + check_opening_hours(p, slots)  # last: routing can move a stop into a closed hour
        tidy_notes(p)
        return p

    feedback = None
    problems: List[str] = []
    fallback: Optional[ItineraryPlan] = None  # a valid plan we asked to improve because it came in low
    for attempt in range(attempts):
        t = time.time()
        plan = _request_plan(slots, candidates, feedback, avoid)
        log.info("plan %s: attempt %d written in %.1fs", slots.get("destination"), attempt + 1, time.time() - t)
        if single:
            for d in plan.days:
                d.city = d.city or cities[0]
        _apply_hotel_price_overrides(plan, hotel_prices, rooms)
        fixed = repair_plan(plan, slots, avoid)  # small slips (a repeated cafe, a day without a sight) cost no retry
        plan._checks = list(fixed) + [
            {"day": c["day"], "place": c["place"], "problem": "Travellers reported a different price",
             "fix": "Priced at Rs {:,.0f} from what they paid (was Rs {:,.0f})".format(c["to"], c["from"])}
            for c in reported_prices.apply(plan, slots)]  # before the budget check, so it fits with real prices
        if fixed:
            log.info("plan %s: repaired %s", slots.get("destination"), "; ".join("{place}: {fix}".format(**c) for c in fixed))
        problems = check(plan)
        if problems and _only_over_budget(problems):
            before = plan_total(plan)
            fit_to_budget(plan, budget, hotel_prices, rooms, single_city=single)  # trim it ourselves (free) before paying for a retry
            problems = check(plan)
            if not problems:
                plan._checks.append({"day": None, "place": "Whole trip", "problem": "Came to Rs {:,.0f}, over your Rs {:,.0f} budget".format(before, budget),
                                     "fix": "Picked a cheaper stay and dropped the priciest extras - now Rs {:,.0f}".format(plan_total(plan))})
        if not problems:
            if plan_total(plan) < budget * TOP_UP:
                before = plan_total(plan)
                if use_budget(plan, budget, hotel_prices, rooms, single_city=single):
                    stay = next((i.place_name for d in plan.days for i in d.items if i.category == "hotel"), "a better stay")
                    plan._checks.append({"day": None, "place": "Whole trip", "problem": "Used only {:.0f}% of your budget".format(before / budget * 100),
                                         "fix": "Upgraded the stay to {} - now Rs {:,.0f}".format(stay, plan_total(plan))})
            if plan_total(plan) < budget * UNDER and attempt < attempts - 1:
                fallback = plan
                problems = ["The plan totals only {:.0f} of the {:.0f} rupee budget. The traveller wants their money used: "
                            "bring it to about {:.0f} with a better stay from the list, better-rated restaurants and paid "
                            "experiences they'd enjoy - never above {:.0f}.".format(plan_total(plan), budget, budget * AIM, budget)]
        if not problems:
            return finish(plan)
        log.info("plan %s: attempt %d needs work: %s", slots.get("destination"), attempt + 1, " | ".join(problems)[:600])
        feedback = " ".join(problems)
        progress.restart_days("Fine-tuning it to fit your budget and days…")
    if fallback is not None:
        # the retry only meant to spend more; it must never cost the traveller a plan that already worked
        log.info("plan %s: keeping the first valid plan (%.0f of %.0f)", slots.get("destination"), plan_total(fallback), budget)
        return finish(fallback)
    raise PlanError(" ".join(problems), cheapest=plan_total(plan) if _only_over_budget(problems) else None)


def repair_plan(plan: ItineraryPlan, slots: dict, avoid: Optional[List[str]] = None) -> List[dict]:
    """Fix slips without another paid call, using real candidates we already fetched: a restaurant or
    sight that repeats (or is on the do-not-include list) becomes an unused candidate of the same kind at
    the same price; a day with no sight gets a free one. Returns what changed."""
    rest: List[dict] = []
    sights: List[dict] = []
    for city in trip_cities(slots):
        info = _candidate_info.get(city.strip().lower()) or {}
        rest += info.get("restaurants") or []
        sights += info.get("sights") or []
    banned = {place_key(a) for a in (avoid or [])}
    # everything already in the plan is off-limits as a replacement, wherever it appears
    taken = {place_key(i.place_name, d.city) for d in plan.days for i in d.items if i.category in ("restaurant", "attraction")}
    seen = set()
    changes: List[dict] = []

    def spare(pool: List[dict], free_only: bool = False) -> Optional[dict]:
        for p in sorted(pool, key=lambda x: -(x.get("rating") or 0)):
            k = place_key(p["name"])
            if k not in taken and k not in banned and (p.get("free") or not free_only):
                return p
        return None

    for d in plan.days:
        for i in d.items:
            if i.category not in ("restaurant", "attraction"):
                continue
            k = place_key(i.place_name, d.city)
            if k in seen or k in banned:
                alt = spare(rest if i.category == "restaurant" else sights)
                if alt is None:
                    continue
                changes.append({"day": d.day_number, "place": i.place_name,
                                "problem": "Already elsewhere in the plan" if k in seen else "On your “don’t include” list",
                                "fix": "Replaced with {}".format(alt["name"])})
                i.place_name, i.notes = alt["name"], None
                k = place_key(alt["name"])
                taken.add(k)
            seen.add(k)
    for d in plan.days:
        if any(i.category == "attraction" for i in d.items):
            continue
        alt = spare(sights, free_only=True)
        if alt is not None:
            taken.add(place_key(alt["name"]))
            d.items.append(PlannedItem(place_name=alt["name"], category="attraction", estimated_cost=0,
                                       notes="Free to visit", time_slot="afternoon"))
            changes.append({"day": d.day_number, "place": alt["name"], "problem": "The day had no sightseeing",
                            "fix": "Added {} (free to visit)".format(alt["name"])})
    return changes


def explain(e: "PlanError", budget: float) -> str:
    """A plain sentence for people (the raw feedback is written for the planner model)."""
    if e.public:
        return str(e)
    if e.cheapest:
        return "The leanest plan comes to about Rs {:,.0f}, more than the Rs {:,.0f} budget. Raise the budget or cut a day.".format(e.cheapest, budget)
    return "There isn't a good plan within those limits. Try a higher budget or fewer days."


# notes that read oddly on their own: pointing at other days, "again", or hedging on the diet
_ODD_NOTE = re.compile(r"\bagain\b|\b(?:like|as|see|same as) (?:on )?day \d|\bif (?:it'?s |you'?re )?(?:a |on a )?(?:non[- ]?veg|veg|vegetarian)\b|\bnon[- ]?veg day\b", re.I)


def tidy_notes(plan: ItineraryPlan) -> int:
    """Drop notes that only make sense next to another stop (the planner is told not to write them)."""
    dropped = 0
    for d in plan.days:
        for i in d.items:
            if i.notes and _ODD_NOTE.search(i.notes):
                i.notes, dropped = None, dropped + 1
    return dropped


def _place_transport(plan: ItineraryPlan) -> None:
    """A day's getting-around line belongs to the day, not to the evening: when a transport item sits in a
    part of the day with nothing else in it (the classic lone evening "Local taxi"), move it to the morning."""
    for d in plan.days:
        for i in d.items:
            if i.category != "transport" or i.time_slot in (None, "morning"):
                continue
            if not any(x is not i and x.category in ("restaurant", "attraction") and x.time_slot == i.time_slot for x in d.items):
                i.time_slot = "morning"


def use_budget(plan: ItineraryPlan, budget: float, hotel_prices: Dict[str, float], rooms: int, single_city: bool = True) -> bool:
    """A plan that leaves a lot of the budget unused: move to the best-priced stay we looked up that still
    keeps the trip under ~98% of the budget (a better room is the biggest, surest upgrade). Real prices only."""
    if not single_city or not hotel_prices:
        return False
    nights = [i for d in plan.days for i in d.items if i.category == "hotel"]
    if not nights:
        return False
    current = nights[0].estimated_cost
    room = budget * 0.98 - plan_total(plan)  # money we can still add
    best = None
    for key, rate in hotel_prices.items():
        extra = (rate * rooms - current) * len(nights)
        if 0 < extra <= room and (best is None or rate > best[1]):
            best = (key, rate)
    if best is None:
        return False
    key, rate = best
    for i in nights:
        i.place_name = _hotel_display.get(key, key.title())
        i.estimated_cost = round(rate * rooms, 2)
        i.notes = "Rs {:.0f} a night per room".format(rate) if rooms > 1 else None
    return True


def _only_over_budget(problems: List[str]) -> bool:
    return bool(problems) and all("exceeds the" in p for p in problems)


def fit_to_budget(plan: ItineraryPlan, budget: float, hotel_prices: Dict[str, float], rooms: int, single_city: bool = True) -> None:
    """Make an over-budget plan affordable without inventing prices: move every night to the cheapest
    stay we priced (one-city trips), then drop the priciest paid sights - always keeping at least one
    sight a day. Meals stay (people eat); every price left is one the planner or our lookup gave."""
    if plan_total(plan) <= budget:
        return
    if single_city and hotel_prices:
        key, rate = min(hotel_prices.items(), key=lambda kv: kv[1])
        per_night = round(rate * rooms, 2)
        for d in plan.days:
            for i in d.items:
                if i.category == "hotel" and i.estimated_cost > per_night:
                    i.place_name = _hotel_display.get(key, key.title())
                    i.estimated_cost = per_night
                    i.notes = "Rs {:.0f} a night per room".format(rate) if rooms > 1 else None
    while plan_total(plan) > budget:
        paid = [(i.estimated_cost, d, i) for d in plan.days for i in d.items
                if i.category == "attraction" and i.estimated_cost > 0
                and sum(1 for x in d.items if x.category == "attraction") > 1]
        if not paid:
            return
        _, day, item = max(paid, key=lambda t: t[0])
        day.items.remove(item)


REPLACEMENT_SYSTEM = """You are an expert budget travel planner for India. The traveller wants to swap out ONE
item in their itinerary for a different real place, without changing anything else about the trip.

Hard constraints:
- category must stay "{category}" - this is a fixed slot in their day, not a free choice.
- estimated_cost must be at most {max_cost} rupees (Indian rupees, for the whole group of {travellers}: per-person price times {travellers}; a hotel is the room rate times {rooms} rooms). Free attractions cost 0.
- Never suggest a place in the avoid list (or another spelling of one) - the traveller is already visiting it elsewhere on this trip or has said no to it.
- Make it a genuinely good pick: well-rated and worth the visit, fitting the traveller's day.
- Diet: {diet_rule}
- Prefer a real place from the candidate list; you may use another well-known real place if none fit.
- notes: at most one short practical tip, or null."""


def _diet_rule(diet: Optional[str]) -> str:
    if diet == "veg":
        return "the traveller is vegetarian - a restaurant must be pure-veg or famous for vegetarian food."
    return "no restriction."


def _request_replacement(destination: str, category: str, max_cost: float, avoid: List[str], reason: Optional[str], candidates: str, diet: Optional[str] = None, travellers: int = 1) -> PlannedItem:
    client = llm.get_client()
    user = "<trip>{}</trip>\n<candidates>\n{}\n</candidates>".format(
        json.dumps(
            {
                "destination": destination,
                "category": category,
                "avoid": avoid,
                "reason_for_swap": llm.wrap_user_text(reason or ""),
            },
            ensure_ascii=False,
        ),
        candidates,
    )

    kwargs = {}
    if "haiku" not in config.PLANNER_MODEL:
        kwargs["output_config"] = {"effort": "medium"}

    resp = llm.call_api(
        lambda: client.messages.parse(
            model=config.PLANNER_MODEL,
            max_tokens=2000,
            system=REPLACEMENT_SYSTEM.format(category=category, max_cost="{:.0f}".format(max_cost), diet_rule=_diet_rule(diet),
                                     travellers=travellers, rooms=rooms_for(travellers)),
            messages=[{"role": "user", "content": user}],
            output_format=PlannedItem,
            **kwargs
        )
    )
    if resp.parsed_output is None:
        raise ReplacementError("The planner returned no usable replacement")
    return resp.parsed_output


def suggest_replacement(
    destination: str, category: str, max_cost: float, avoid: List[str], reason: Optional[str] = None,
    diet: Optional[str] = None, travellers: int = 1,
) -> PlannedItem:
    """A single real replacement for one itinerary slot: same category, within the old item's
    cost, never a place already elsewhere on the trip. Raises ReplacementError if the LLM can't
    produce a valid one (used by assistant.py's replace_item tool - a scoped swap of exactly one
    item, as opposed to create_plan/update_plan which rebuild a whole trip's worth of days)."""
    candidates, _, hotel_prices = gather_candidates(destination)
    item = _request_replacement(destination, category, max_cost, avoid, reason, candidates, diet, travellers)

    item.category = category  # the slot's category is fixed regardless of what came back
    if item.estimated_cost < 0 or item.estimated_cost > max_cost + 1e-6:
        raise ReplacementError(
            "The suggested replacement ({:.0f} rupees) doesn't fit the {:.0f} rupee limit for this item".format(
                item.estimated_cost, max_cost
            )
        )
    if place_key(item.place_name, destination) in {place_key(a, destination) for a in avoid}:
        raise ReplacementError("The suggested replacement is already elsewhere in the itinerary")

    if category == "hotel":
        typical = hotel_prices.get(item.place_name.strip().lower())
        if typical is not None and typical * rooms_for(travellers) <= max_cost + 1e-6:
            item.estimated_cost = round(typical * rooms_for(travellers), 2)

    return item


def infer_time_slots(items: List[PlannedItem]) -> List[str]:
    """Fallback for items the planner left unlabelled: the hotel is the night's stay, everything
    else is spread over the day by its position (the plan is already chronological)."""
    others = [i for i, it in enumerate(items) if it.category != "hotel"]
    out = []
    for idx, it in enumerate(items):
        if it.time_slot:
            out.append(it.time_slot)
        elif it.category == "hotel":
            out.append("morning")
        else:
            frac = others.index(idx) / max(len(others), 1)
            out.append("morning" if frac < 0.3 else "afternoon" if frac < 0.6 else "evening" if frac < 0.8 else "night")
    return out


def _insert_days(db: Session, trip: Trip, plan: ItineraryPlan, day_offset: int) -> None:
    """Insert `plan`'s days, renumbered to start at `day_offset` (plan day 1 -> day_offset, day 2 -> day_offset+1, ...)."""
    for d in sorted(plan.days, key=lambda x: x.day_number):
        number = day_offset + d.day_number - 1
        cities = trip.cities or [trip.destination]
        city = next((c for c in cities if d.city and c.strip().lower() == d.city.strip().lower()), cities[0] if len(cities) == 1 else d.city)
        day = Day(id=uuid.uuid4(), trip_id=trip.id, day_number=number, date=dates.day_date(trip.start_date, number), city=city)
        db.add(day)
        db.flush()
        # the stay is the day's base: always first in the Morning, whatever slot the planner gave it
        items = sorted(d.items, key=lambda it: it.category != "hotel")  # stable: everything else keeps its order
        slots = ["morning" if it.category == "hotel" else s for it, s in zip(items, infer_time_slots(items))]
        for order, item in enumerate(items, start=1):
            db.add(
                ItineraryItem(
                    id=uuid.uuid4(),
                    day_id=day.id,
                    place_name=tidy_name(item.place_name, city),
                    category=item.category,
                    estimated_cost=max(item.estimated_cost, 0),
                    order_in_day=order,
                    notes=(item.notes or None) and item.notes.strip()[:300],
                    time_slot=slots[order - 1],
                )
            )


def save_plan(db: Session, trip: Trip, plan: ItineraryPlan) -> None:
    """Replace the WHOLE trip's itinerary with `plan`. Caller commits."""
    trip.plan_checks = list(getattr(plan, "_checks", []) or [])  # what the final checks fixed, shown with the trip
    for day in db.query(Day).filter(Day.trip_id == trip.id).all():
        db.delete(day)
    db.flush()
    _insert_days(db, trip, plan, day_offset=1)
    trip.status = "active"


def replace_days_from(db: Session, trip: Trip, plan: ItineraryPlan, from_day_number: int) -> None:
    """Replace only the days from `from_day_number` onward (earlier/completed days are untouched).
    Used by the automatic budget rebalancer. Caller commits."""
    trip.plan_checks = list(getattr(plan, "_checks", []) or [])
    for day in db.query(Day).filter(Day.trip_id == trip.id, Day.day_number >= from_day_number).all():
        db.delete(day)
    db.flush()
    _insert_days(db, trip, plan, day_offset=from_day_number)
