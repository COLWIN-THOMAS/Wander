"""Long trips as "hub and spoke": stay in a base, explore what's around it with day trips, then move on.

A 15-day Kerala trip shouldn't be one hotel and fifteen days of driving, or fifteen hotels. Travellers
stay 2-4 nights somewhere, see everything within a comfortable day trip, then move to the next area.
This module decides those bases, in four steps (pure geometry on real Google Places coordinates; no AI):

1. Harvest - the region's notable places (top sights, must-sees, the traveller's interests), each
   weighted by how famous it is: rating x log(number of reviews).
2. Bucket and merge - places are bucketed into Uber H3 hexagonal cells (resolution 5, ~250 km^2), the
   same grid ride-hailing apps use to group demand by area. Neighbouring cells are merged greedily
   (closest pair first) while the merged area still fits a day trip (every place within DAY_TRIP_KM
   of the area's weighted centre). Each merged area is a candidate base.
3. Choose and order - the most valuable areas become bases (about one every 3.5 days), each staying at
   its weighted medoid (the place with the least weighted distance to everything else in the area). Bases
   are ordered into a route with nearest-neighbour + 2-opt (an open path: no backtracking).
4. Allocate days - in proportion to how much there is to see in each area, at least MIN_DAYS each,
   using the largest-remainder method so the total is exact. The road distance between consecutive
   bases is kept so the move can be costed and put first thing on the new base's first day.

This follows the Orienteering Problem with Hotel Selection (daily trips from a chosen hotel) with the
"fair days" idea that later days shouldn't be weaker than the first ones.
"""
import logging
import math
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import h3

from pydantic import BaseModel

from app import config
from app.services import google_places, llm
from app.services.route_optimizer import Place, haversine_km, order_day

log = logging.getLogger(__name__)

LONG_TRIP_DAYS = 7      # from this length a trip is planned base by base, in chunks
H3_RES = 5              # ~252 km^2 cells, ~8.5 km edge: a town and its immediate surroundings
DAY_TRIP_KM = 60        # every place in an area within this many ROAD km of its centre: an easy day out and back
DAYS_PER_BASE = 3.5     # roughly how long people stay in one base
MIN_DAYS = 2            # never fewer days than this in a base (a move day plus a full day)
MAX_BASES = 6
ROAD_FACTOR = 1.35      # straight-line km -> typical Indian road km

_STATE_WORDS = {"india", "bharat", "keralam", "kerala", "rajasthan", "goa", "karnataka", "tamil nadu", "himachal pradesh", "uttarakhand",
                "maharashtra", "gujarat", "punjab", "uttar pradesh", "madhya pradesh", "west bengal", "odisha", "assam",
                "sikkim", "meghalaya", "jammu and kashmir", "ladakh", "andhra pradesh", "telangana", "bihar", "jharkhand",
                "chhattisgarh", "haryana", "delhi", "puducherry", "arunachal pradesh", "nagaland", "manipur", "mizoram",
                "tripura", "andaman and nicobar islands"}


@dataclass
class Spot:
    name: str
    lat: float
    lon: float
    weight: float
    address: str = ""


@dataclass
class Area:
    spots: List[Spot]
    lat: float = 0.0
    lon: float = 0.0
    weight: float = 0.0
    cells: set = field(default_factory=set)

    def recentre(self) -> None:
        w = sum(s.weight for s in self.spots) or 1.0
        self.lat = sum(s.lat * s.weight for s in self.spots) / w
        self.lon = sum(s.lon * s.weight for s in self.spots) / w
        self.weight = sum(s.weight for s in self.spots)


@dataclass
class Segment:
    base: str               # where you stay, e.g. "Munnar"
    area: str               # what to search for, e.g. "Munnar, Kerala"
    lat: float
    lon: float
    days: int
    from_day: int = 1
    to_day: int = 1
    transfer_km: float = 0.0  # road km from the previous base (0 for the first)
    highlights: List[str] = field(default_factory=list)
    continues: bool = False   # a later chunk of the same base (no move, same stay)
    siblings: int = 1         # how many chunks this base is planned in


def _km(a_lat, a_lon, b_lat, b_lon) -> float:
    return haversine_km(Place("a", a_lat, a_lon), Place("b", b_lat, b_lon))


def weight_of(p: dict) -> float:
    """How much a place is worth a visit: its rating, scaled by how many people rated it."""
    return float(p.get("rating") or 4.0) * math.log10(10 + float(p.get("userRatingCount") or 0))


# ---------------------------------------------------------------------------------------- 1. harvest

def harvest(destination: str, preferences: Optional[List[str]] = None) -> List[Spot]:
    """The region's notable places, with coordinates and weights. Several searches at once (Google ranks
    differently per query), merged by place id. Wider searches pick up places just outside a city name."""
    terms = [None, "famous places to visit", "best day trips and places near", google_places_must_see()]
    terms += [t.strip() for t in (preferences or [])[:2] if t and t.strip()]
    with ThreadPoolExecutor(max_workers=len(terms)) as pool:
        results = list(pool.map(lambda t: _search(destination, t), terms))
    seen, spots = set(), []
    for places in results:
        for p in places:
            loc = p.get("location") or {}
            pid = p.get("id") or (p.get("displayName") or {}).get("text")
            if not pid or pid in seen or "latitude" not in loc:
                continue
            seen.add(pid)
            spots.append(Spot(name=(p.get("displayName") or {}).get("text", "?"), lat=loc["latitude"], lon=loc["longitude"],
                              weight=weight_of(p), address=p.get("formattedAddress") or ""))
    return spots


def in_region(spots: List[Spot], destination: str) -> List[Spot]:
    """Drop places that aren't really in the region. A wide search can return e.g. "Kerala House" in New
    Delhi for "Kerala": when most addresses name the region, require it; and drop anything far from the
    weighted median centre (more than max(250 km, 2.5x the median distance))."""
    if not spots:
        return spots
    name = destination.strip().lower()
    named = [s for s in spots if name and name in (s.address or "").lower()]
    if len(named) >= 0.6 * len(spots):
        spots = named
    lat = _wmedian([s.lat for s in spots], [s.weight for s in spots])
    lon = _wmedian([s.lon for s in spots], [s.weight for s in spots])
    dist = [_km(lat, lon, s.lat, s.lon) for s in spots]
    typical = sorted(dist)[len(dist) // 2]
    limit = max(250.0, 2.5 * typical)
    return [s for s, d in zip(spots, dist) if d <= limit]


def _wmedian(values: List[float], weights: List[float]) -> float:
    pairs = sorted(zip(values, weights))
    half, run = sum(weights) / 2.0, 0.0
    for v, w in pairs:
        run += w
        if run >= half:
            return v
    return pairs[-1][0]


def google_places_must_see() -> str:
    from app.services.planner import MUST_SEE_TERM
    return MUST_SEE_TERM


def _search(destination: str, term: Optional[str]) -> List[dict]:
    try:
        return google_places.search_places(destination, "attraction", query_term=term)
    except google_places.PlacesError as e:
        log.warning("region search failed (%s): %s", term, e)
        return []


# ---------------------------------------------------------------------------------- 2. bucket/merge

def areas_of(spots: List[Spot], radius_km: float = DAY_TRIP_KM) -> List[Area]:
    """H3 buckets first (cheap, exact neighbourhoods), then greedy agglomerative merging of the closest
    pair of areas while the merged area still fits a day trip from its centre."""
    by_cell: Dict[str, List[Spot]] = {}
    for s in spots:
        by_cell.setdefault(h3.latlng_to_cell(s.lat, s.lon, H3_RES), []).append(s)
    areas = []
    for cell, members in by_cell.items():
        a = Area(spots=list(members), cells={cell})
        a.recentre()
        areas.append(a)

    def fits(merged: Area) -> bool:
        # by ROAD: 60 km straight across the hills is a three-hour drive, not a day trip
        return all(_km(merged.lat, merged.lon, s.lat, s.lon) * ROAD_FACTOR <= radius_km for s in merged.spots)

    while len(areas) > 1:
        best = None
        for i in range(len(areas)):
            for j in range(i + 1, len(areas)):
                d = _km(areas[i].lat, areas[i].lon, areas[j].lat, areas[j].lon)
                if d <= radius_km * 1.5 and (best is None or d < best[0]):
                    best = (d, i, j)
        if best is None:
            break
        _, i, j = best
        merged = Area(spots=areas[i].spots + areas[j].spots, cells=areas[i].cells | areas[j].cells)
        merged.recentre()
        if not fits(merged):
            # the closest pair can't be one day-trip area; try the next closest pairs before giving up
            candidates = sorted(((_km(areas[a].lat, areas[a].lon, areas[b].lat, areas[b].lon), a, b)
                                 for a in range(len(areas)) for b in range(a + 1, len(areas))))
            done = False
            for d, a, b in candidates:
                if d > radius_km * 1.5:
                    break
                m = Area(spots=areas[a].spots + areas[b].spots, cells=areas[a].cells | areas[b].cells)
                m.recentre()
                if fits(m):
                    areas = [x for k, x in enumerate(areas) if k not in (a, b)] + [m]
                    done = True
                    break
            if not done:
                break
            continue
        areas = [x for k, x in enumerate(areas) if k not in (i, j)] + [merged]
    return sorted(areas, key=lambda a: -a.weight)


# --------------------------------------------------------------------------------- 3. choose/order

def medoid(area: Area) -> Spot:
    """Where to stay: the place with the least weighted distance to everything else in the area."""
    return min(area.spots, key=lambda s: sum(o.weight * _km(s.lat, s.lon, o.lat, o.lon) for o in area.spots))


_ROAD_WORDS = re.compile(r"\b(rd|road|p\.?\s?o|po|junction|jn|via|highway|nh\s?\d+|sh\s?\d+|bypass|street|st)\b\.?", re.I)


def _clean_place(part: str) -> str:
    return " ".join(_ROAD_WORDS.sub(" ", part).split()).strip(" .-")


def _key(name: str) -> str:
    """Spelling-proof key: Athirappilly / Athirapally / Athirapilly all start "athira"."""
    letters = "".join(ch for ch in name.lower() if ch.isalpha())
    return letters[:6]


def town_of(area: Area) -> str:
    """The area's name as travellers know it. Candidates are the town-like parts of the places' addresses
    (never landmark names). Spelling variants count as one town. Each is scored by how many of the area's places carry it, and boosted when famous places are
    named after it ("Athirapilly View Point", "Munnar Tea Museum") - that's the name people use, over
    official sub-areas like "Kannan Devan Hills" or "Pariyaram"."""
    score: Counter = Counter()
    spelling: Dict[str, Counter] = {}
    for s in area.spots:
        parts = [_clean_place(p) for p in (s.address or "").split(",")]
        parts = [p for p in parts if p and p.lower() not in _STATE_WORDS and not any(ch.isdigit() for ch in p)
                 and p.lower().split(" ")[0] not in _STATE_WORDS and len(p) >= 3]
        for k, p in enumerate(parts[-4:]):
            key = _key(p)
            score[key] += s.weight * (1.0 + 0.25 * k)  # nearer the state = more likely the town
            spelling.setdefault(key, Counter())[p] += 1
    if not score:
        return medoid(area).name
    name_words = [_key(w) for s in area.spots for w in s.name.split() if len(w) >= 4]
    for key in list(score):
        mentions = sum(1 for w in name_words if w == key)
        if mentions:
            score[key] *= 1.0 + 0.5 * mentions  # a tie-breaker towards the name famous places carry
    best = score.most_common(1)[0][0]
    return spelling[best].most_common(1)[0][0]


def choose_bases(areas: List[Area], days: int) -> List[Area]:
    """The most worthwhile areas, one per ~3.5 days, never so many that a base gets fewer than MIN_DAYS."""
    if not areas:
        return []
    top = areas[0].weight
    meaningful = [a for a in areas if a.weight >= top * 0.12]  # drop a lone minor spot far from everything
    k = max(1, min(round(days / DAYS_PER_BASE), MAX_BASES, len(meaningful), days // MIN_DAYS))
    return meaningful[:k]


def order_bases(bases: List[Area], start: Optional[tuple] = None) -> List[Area]:
    """The shortest route through every base, visiting each once with no backtracking. There are at most
    MAX_BASES bases, so the exact optimum is cheap: Held-Karp dynamic programming over subsets (open path).
    With a known arrival point the route begins at the base nearest it; otherwise any base may begin it."""
    n = len(bases)
    if n <= 1:
        return list(bases)
    d = [[_km(a.lat, a.lon, b.lat, b.lon) for b in bases] for a in bases]
    starts = [min(range(n), key=lambda i: _km(start[0], start[1], bases[i].lat, bases[i].lon))] if start else list(range(n))
    INF = float("inf")
    best = (INF, None)
    for s0 in starts:
        # cost[mask][j]: shortest path from s0 covering `mask`, ending at j
        cost = {(1 << s0, s0): (0.0, None)}
        for mask in range(1 << n):
            if not mask & (1 << s0):
                continue
            for j in range(n):
                cur = cost.get((mask, j))
                if cur is None:
                    continue
                for k in range(n):
                    if mask & (1 << k):
                        continue
                    key = (mask | (1 << k), k)
                    val = cur[0] + d[j][k]
                    if val < cost.get(key, (INF, None))[0]:
                        cost[key] = (val, j)
        full = (1 << n) - 1
        for j in range(n):
            if (full, j) in cost and cost[(full, j)][0] < best[0]:
                best = (cost[(full, j)][0], (s0, j, cost))
    _, (s0, last, cost) = best
    order, mask, j = [], (1 << n) - 1, last
    while j is not None:
        order.append(j)
        prev = cost[(mask, j)][1]
        mask ^= 1 << j
        j = prev
    return [bases[i] for i in reversed(order)]


def allocate_days(bases: List[Area], days: int) -> List[int]:
    """Days per base in proportion to what there is to see, at least MIN_DAYS each, summing exactly to
    `days` (largest-remainder method)."""
    k = len(bases)
    if k == 1:
        return [days]
    spare = days - MIN_DAYS * k
    total = sum(b.weight for b in bases) or 1.0
    raw = [spare * b.weight / total for b in bases]
    out = [MIN_DAYS + int(r) for r in raw]
    leftovers = sorted(range(k), key=lambda i: -(raw[i] - int(raw[i])))
    for i in leftovers[: days - sum(out)]:
        out[i] += 1
    return out


# ------------------------------------------------------------------------------------- naming

class _BaseName(BaseModel):
    index: int
    town: str


class _BaseNames(BaseModel):
    bases: List[_BaseName]


NAMING_SYSTEM = """You name the bases of a long trip in India. Each base is an area where a traveller stays a few nights,
given as its centre's coordinates and its best-known places. For each, give the short name travellers use for the
place they'd stay - a town or village (e.g. "Munnar", "Athirappilly", "Varkala", "Alleppey", "Fort Kochi") - never
a landmark, temple, junction or official sub-area. Keep every index exactly once."""


def name_bases(areas: List["Area"], region: str) -> List[str]:
    """Town names as travellers know them, from one small Claude Haiku call for the whole route (it knows
    "Athirappilly" where addresses only say "Pariyaram"). Falls back to the address vote if unavailable."""
    fallback = [town_of(a) for a in areas]
    listing = [{"index": i, "centre": [round(a.lat, 3), round(a.lon, 3)], "address_hint": fallback[i],
                "places": [s.name for s in sorted(a.spots, key=lambda s: -s.weight)[:6]]} for i, a in enumerate(areas)]
    try:
        client = llm.get_client()
        resp = llm.call_api(lambda: client.messages.parse(
            model=config.CHAT_MODEL, max_tokens=400, system=NAMING_SYSTEM,
            messages=[{"role": "user", "content": "<region>{}</region>\n<bases>{}</bases>".format(
                llm.wrap_user_text(region), __import__("json").dumps(listing, ensure_ascii=False))}],
            output_format=_BaseNames))
        got = {b.index: b.town.strip() for b in (resp.parsed_output.bases if resp.parsed_output else [])}
    except (llm.LLMUnavailable, Exception) as e:  # noqa: BLE001 - names are a nicety; never block the trip
        log.warning("base naming unavailable: %s", e)
        got = {}
    return [(got.get(i) or fallback[i])[:40] for i in range(len(areas))]


# ------------------------------------------------------------------------------------- the route

def plan_route(destination: str, days: int, preferences: Optional[List[str]] = None,
               start: Optional[tuple] = None, state: str = "") -> List[Segment]:
    """The bases of a long trip, in visiting order, with day ranges and transfer distances. An empty list
    when the region can't be mapped (then the trip is planned the usual way)."""
    spots = in_region(harvest(destination, preferences), destination)
    if len(spots) < 4:
        return []
    bases = order_bases(choose_bases(areas_of(spots), days), start)
    if not bases:
        return []
    split = allocate_days(bases, days)
    segments, day, prev = [], 1, None
    region = state or destination
    names = name_bases(bases, region)
    for area, n, town in zip(bases, split, names):
        stay = medoid(area)
        segments.append(Segment(
            base=town, area="{}, {}".format(town, region) if region.lower() not in town.lower() else town,
            lat=stay.lat, lon=stay.lon, days=n, from_day=day, to_day=day + n - 1,
            transfer_km=round(_km(prev.lat, prev.lon, stay.lat, stay.lon) * ROAD_FACTOR) if prev else 0.0,
            highlights=[s.name for s in sorted(area.spots, key=lambda s: -s.weight)[:6]],
        ))
        day += n
        prev = stay
    # two neighbouring bases in the same town are one base
    merged: List[Segment] = []
    for s in segments:
        if merged and merged[-1].base == s.base:
            m = merged[-1]
            m.days += s.days
            m.to_day = s.to_day
            m.highlights = (m.highlights + s.highlights)[:8]
        else:
            merged.append(s)
    return merged


def explicit_route(cities: List[str], days: int) -> List[Segment]:
    """The traveller named the places themselves: keep their order, split the days fairly."""
    coords = []
    for c in cities:
        found = _search(c, None)
        loc = (found[0].get("location") if found else None) or {}
        coords.append((loc.get("latitude"), loc.get("longitude")))
    k = len(cities)
    base, extra = divmod(days, k)
    split = [base + (1 if i < extra else 0) for i in range(k)]
    segments, day = [], 1
    for i, (c, n) in enumerate(zip(cities, split)):
        lat, lon = coords[i]
        prev = coords[i - 1] if i else None
        km = round(_km(prev[0], prev[1], lat, lon) * ROAD_FACTOR) if prev and None not in prev and lat is not None else 0.0
        segments.append(Segment(base=c, area=c, lat=lat or 0.0, lon=lon or 0.0, days=n, from_day=day, to_day=day + n - 1, transfer_km=km))
        day += n
    return [s for s in segments if s.days > 0]


def transfer_fare(km: float, travellers: int, style: str) -> float:
    """A fair set-aside for moving between bases: bus/train per person on smaller budgets, a private cab
    (per car of 4) on comfort trips."""
    if km <= 0:
        return 0.0
    if style == "comfort":
        return round(km * 14 * max(1, math.ceil(travellers / 4)), -1)
    per_km = 1.2 if style == "shoestring" else 2.2
    return round(max(150, km * per_km) * max(1, travellers), -1)
