"""Opening hours: make sure every stop is planned for a time it's actually open.

Google gives each candidate place its regular weekly hours (`regularOpeningHours.periods`, days 0 =
Sunday .. 6 = Saturday, no `close` = open 24 hours). After a plan is written - and after stops are
reordered for the route, which can shuffle a fort into the evening - `repair()` checks every stop:

- a sight that isn't open in its part of the day moves to a part of the same day when it is;
- a sight closed that whole weekday swaps days with another sight that is open on both days;
- a restaurant that isn't open for its meal swaps meals with another restaurant that day, or is
  replaced by another well-rated restaurant from the candidate list that is open then;
- places with no hours data follow a safe rule: forts, palaces, museums and the like only in daytime;
- an evening left with nothing to do gets a free place that's open then (a bazaar, ghat, viewpoint).
Pure functions over the plan; nothing here calls a paid API."""
import datetime
import re
from typing import Dict, List, Optional, Tuple

# minutes since midnight for each part of the day, matching the plan's labels
WINDOWS = {"morning": (7 * 60, 11 * 60), "afternoon": (12 * 60, 16 * 60), "evening": (17 * 60, 20 * 60), "night": (20 * 60, 23 * 60 + 30)}
ORDER = ("morning", "afternoon", "evening", "night")
NEED = {"attraction": 60, "restaurant": 45}  # minutes open inside the window for a visit / a meal
DAY_NAMES = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
WEEK = 7 * 24 * 60

# with no hours data: places like these close by early evening
DAYTIME_ONLY = re.compile(r"\b(fort|qila|palace|mahal|museum|observatory|mantar|gallery|tomb|maqbara|zoo|garden|bagh|"
                          r"park|caves?|monument|stepwell|baori|baoli|haveli|cenotaph|chhatri|sanctuary|dam|waterfall)\b", re.I)


def _key(name: str) -> str:
    from app.services.planner import place_key  # late import: planner imports this module
    return place_key(name)


def periods_of(place: dict) -> Optional[list]:
    return ((place.get("regularOpeningHours") or {}).get("periods")) or None


def _intervals(periods: list) -> List[Tuple[int, int]]:
    """Weekly open intervals in minutes from Sunday 00:00 (an interval may wrap past Saturday)."""
    out = []
    for p in periods:
        o = p.get("open") or {}
        c = p.get("close")
        start = o.get("day", 0) * 1440 + o.get("hour", 0) * 60 + o.get("minute", 0)
        if c is None:  # open 24 hours
            return [(0, WEEK)]
        end = c.get("day", 0) * 1440 + c.get("hour", 0) * 60 + c.get("minute", 0)
        if end <= start:
            end += WEEK
        out.append((start, end))
    return out


def open_minutes(periods: list, weekday: int, slot: str) -> int:
    """How many minutes of `slot` on Google weekday `weekday` (0 = Sunday) the place is open."""
    lo, hi = WINDOWS[slot]
    a, b = weekday * 1440 + lo, weekday * 1440 + hi
    total = 0
    for s, e in _intervals(periods):
        for shift in (-WEEK, 0, WEEK):
            total += max(0, min(b, e + shift) - max(a, s + shift))
    return min(total, hi - lo)


def fits(periods: Optional[list], category: str, slot: str, weekday: Optional[int]) -> Optional[bool]:
    """True/False when we know; None when there's no hours data. Without a date, a place has to be
    open at that time on most days (5 of 7) to count."""
    if not periods:
        return None
    need = min(NEED.get(category, 60), WINDOWS[slot][1] - WINDOWS[slot][0])
    if category == "attraction" and slot == "night":
        need = 90  # not a sight that shuts an hour after you arrive
    if weekday is not None:
        return open_minutes(periods, weekday, slot) >= need
    return sum(open_minutes(periods, d, slot) >= need for d in range(7)) >= 5


def open_any(periods: Optional[list], category: str, weekday: Optional[int]) -> Optional[bool]:
    if not periods:
        return None
    return any(fits(periods, category, s, weekday) for s in ORDER)


def summary(periods: Optional[list]) -> str:
    """Short hours text for the planner prompt: "open 24h", "9:00-17:30", "9:00-17:30, closed Mon"."""
    if not periods:
        return ""
    iv = _intervals(periods)
    if iv == [(0, WEEK)]:
        return "open 24h"
    by_day: Dict[int, List[Tuple[int, int]]] = {}
    for s, e in iv:
        by_day.setdefault((s // 1440) % 7, []).append((s % 1440, (s % 1440) + (e - s)))
    closed = [DAY_NAMES[d] for d in range(7) if d not in by_day]
    common: Dict[tuple, int] = {}
    for spans in by_day.values():
        common[tuple(spans)] = common.get(tuple(spans), 0) + 1
    spans = max(common, key=common.get) if common else ()
    fmt = lambda m: "{}:{:02d}".format((m // 60) % 24, m % 60)  # noqa: E731
    text = ", ".join("{}-{}".format(fmt(s), fmt(e)) for s, e in spans)
    return text + (", closed {}".format("/".join(closed)) if closed else "")


def google_weekday(start_date: Optional[datetime.date], day_number: int) -> Optional[int]:
    if not start_date:
        return None
    d = start_date + datetime.timedelta(days=day_number - 1)
    return (d.weekday() + 1) % 7  # Python Monday=0 -> Google Sunday=0


def _daytime_only(name: str) -> bool:
    return bool(DAYTIME_ONLY.search(name or ""))


def _ok(item, slot: str, hours: Dict[str, list], weekday: Optional[int]) -> bool:
    if item.category not in ("attraction", "restaurant"):
        return True
    f = fits(hours.get(_key(item.place_name)), item.category, slot, weekday)
    if f is not None:
        return f
    # no data: forts, palaces and museums mostly close by 5:30pm - keep them to the morning and afternoon
    return not (item.category == "attraction" and slot in ("evening", "night") and _daytime_only(item.place_name))


def _nearest_slots(slot: str) -> List[str]:
    i = ORDER.index(slot)
    return sorted((s for s in ORDER if s != slot), key=lambda s: (abs(ORDER.index(s) - i), ORDER.index(s) > i))


def repair(plan, hours: Dict[str, list], start_date: Optional[datetime.date] = None,
           spare_restaurants: Optional[List[dict]] = None, spare_sights: Optional[List[dict]] = None) -> List[dict]:
    """Fix every stop planned for a time it's closed. Returns a log of what changed (for logs/tests).
    `spare_*`: candidate places as {"name", "periods", "rating"} that aren't in the plan yet."""
    changes: List[dict] = []  # each: {"day", "place", "problem", "fix"} - kept with the trip, shown to the traveller
    used = {_key(i.place_name) for d in plan.days for i in d.items}
    spare_restaurants = [p for p in (spare_restaurants or []) if _key(p["name"]) not in used]
    spare_sights = [p for p in (spare_sights or []) if _key(p["name"]) not in used]

    # 1. sights closed all day on their weekday: swap days with a sight that's open on both
    for d in plan.days:
        wd = google_weekday(start_date, d.day_number)
        if wd is None:
            break
        for it in [i for i in d.items if i.category == "attraction"]:
            if open_any(hours.get(_key(it.place_name)), "attraction", wd) is not False:
                continue
            for other_day in plan.days:
                if other_day is d:
                    continue
                owd = google_weekday(start_date, other_day.day_number)
                mate = next((o for o in other_day.items if o.category == "attraction"
                             and open_any(hours.get(_key(o.place_name)), "attraction", wd) is not False
                             and open_any(hours.get(_key(it.place_name)), "attraction", owd)), None)
                if mate:
                    d.items[d.items.index(it)], other_day.items[other_day.items.index(mate)] = mate, it
                    mate.time_slot, it.time_slot = it.time_slot, mate.time_slot
                    changes.append({"day": d.day_number, "place": it.place_name, "problem": "Closed on {}s".format(DAY_NAMES[wd]),
                                    "fix": "Swapped with {} on day {}".format(mate.place_name, other_day.day_number)})
                    break

    for d in plan.days:
        wd = google_weekday(start_date, d.day_number)
        # 2. sights at a time they're closed: move to the nearest part of the day they're open
        for it in d.items:
            if it.category != "attraction" or not it.time_slot or _ok(it, it.time_slot, hours, wd):
                continue
            for s in _nearest_slots(it.time_slot):
                if _ok(it, s, hours, wd):
                    hrs = summary(hours.get(_key(it.place_name)))
                    changes.append({"day": d.day_number, "place": it.place_name,
                                    "problem": "Not open in the {}{}".format(it.time_slot, " (hours {})".format(hrs) if hrs else " - places like this close by early evening"),
                                    "fix": "Moved to the {}".format(s)})
                    it.time_slot = s
                    break
        # 3. restaurants closed for their meal: swap meals, else a nearby open restaurant
        meals = [i for i in d.items if i.category == "restaurant" and i.time_slot]
        for it in meals:
            if _ok(it, it.time_slot, hours, wd):
                continue
            mate = next((o for o in meals if o is not it and _ok(o, it.time_slot, hours, wd) and _ok(it, o.time_slot, hours, wd)), None)
            if mate:
                changes.append({"day": d.day_number, "place": it.place_name, "problem": "Not open in the {}".format(it.time_slot),
                                "fix": "Swapped with {} ({} instead)".format(mate.place_name, mate.time_slot)})
                it.time_slot, mate.time_slot = mate.time_slot, it.time_slot
                continue
            alt = next((p for p in sorted(spare_restaurants, key=lambda p: -(p.get("rating") or 0))
                        if fits(p.get("periods"), "restaurant", it.time_slot, wd)), None)
            if alt:
                changes.append({"day": d.day_number, "place": it.place_name, "problem": "Not open in the {}".format(it.time_slot),
                                "fix": "Replaced with {}, which is open then".format(alt["name"])})
                spare_restaurants.remove(alt)
                it.place_name, it.notes = alt["name"], None  # same kind of meal, same price band
        # 4. an evening with nothing to do: a free place that's open then
        if not any(i.time_slot == "evening" and i.category in ("attraction", "restaurant") for i in d.items):
            spot = next((p for p in spare_sights if p.get("free") and fits(p.get("periods"), "attraction", "evening", wd)), None)
            if spot:
                from app.services.planner import PlannedItem
                spare_sights.remove(spot)
                d.items.append(PlannedItem(place_name=spot["name"], category="attraction", estimated_cost=0,
                                           notes="Free to wander in the evening", time_slot="evening"))
                changes.append({"day": d.day_number, "place": spot["name"], "problem": "The evening had nothing to do",
                                "fix": "Added {} - free, and open in the evening".format(spot["name"])})
        # keep the day in time order
        d.items.sort(key=lambda i: (ORDER.index(i.time_slot) if i.time_slot in ORDER else 4, i.category != "hotel"))
    return changes
