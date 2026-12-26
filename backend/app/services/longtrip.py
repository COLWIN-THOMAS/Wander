"""Long trips, planned in chunks so nobody waits minutes.

A 15-20 day plan in one go is slow (minutes of AI time) and fragile (one long answer, one point of
failure). Instead the trip is split into its bases (services/regions): the first base's days are planned
right away and shown, and every other base is planned in the background, several at once. Each part:

- is planned for its own area, its own dates (so opening hours are checked on the right weekdays), and a
  fair share of the budget, with the move from the previous base set aside and put first on its first day;
- sleeps in its base every night (except the very last day of the trip);
- is checked against everything already in the trip before it's saved: a repeat is swapped for an unused
  place from that area (services/planner.repair_plan), so nothing appears twice;
- is saved as soon as it's ready, so the trip fills in day by day. A part that fails is retried once, then
  marked so the traveller can retry it.

Progress lives on the trip (trips.build): {"status": "building"|"ready"|"partial", "segments": [...]}.
"""
import datetime
import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models.day import Day
from app.models.itinerary_item import ItineraryItem
from app.models.plan_job import PlanJob
from app.models.trip import Trip
from app.services import dates, planner, regions, usage

log = logging.getLogger(__name__)

PARALLEL = 10         # parts planned at once in the background: a 30-day trip is ~9 chunks, so one wave
CHUNK_DAYS = 4        # the most days one AI request plans: short answers come back in ~20-30s
FIRST_DAYS = 2        # the part planned while the traveller waits is short, so their first days show in ~15s
LEASE_SECONDS = 300   # a running job not finished by then (its server stopped) is picked up again
MAX_ATTEMPTS = 2      # tries per part before it's marked failed (and the traveller can retry)
POLL_SECONDS = 5      # how often the dispatcher looks for work it wasn't told about (another server's, a lease run out)
STALE_MINUTES = 45    # last resort for trips built before the job table: "planning" this long is shown as failed
ENABLED = True        # tests turn the background dispatcher off and run jobs themselves (run_pending)
_pool = ThreadPoolExecutor(max_workers=PARALLEL, thread_name_prefix="longtrip")
_trip_locks: Dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
_wake = threading.Event()
_state = {"thread": None, "active": 0}
_state_lock = threading.Lock()


def _lock_for(trip_id) -> threading.Lock:
    with _locks_guard:
        return _trip_locks.setdefault(str(trip_id), threading.Lock())


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def enqueue(db: Session, trip: Trip, slots: dict, route: List[regions.Segment], i: int, share: float, user_id) -> None:
    """Save a part to plan in the background. It's in the same transaction as the trip, so either both are
    saved or neither; the dispatcher is woken once the transaction commits."""
    payload = {"slots": json.loads(json.dumps(slots, default=str)), "route": [vars(s) for s in route], "share": share,
               "gen": (trip.build or {}).get("gen")}
    db.add(PlanJob(trip_id=trip.id, user_id=user_id, part=i, payload=json.loads(json.dumps(payload, default=str)),
                   status="queued", attempts=0, run_after=_now()))
    db.info["longtrip_wake"] = True


@event.listens_for(Session, "after_commit")
def _launch(session: Session) -> None:
    if session.info.pop("longtrip_wake", False):
        wake()


@event.listens_for(Session, "after_rollback")
def _drop(session: Session) -> None:
    session.info.pop("longtrip_wake", None)


def wake() -> None:
    if not ENABLED:
        return
    ensure_dispatcher()
    _wake.set()


def ensure_dispatcher() -> None:
    """Start the dispatcher thread once per process (on startup, and again if it ever died)."""
    if not ENABLED:
        return
    with _state_lock:
        t = _state["thread"]
        if t is not None and t.is_alive():
            return
        t = threading.Thread(target=_dispatch_forever, name="longtrip-dispatcher", daemon=True)
        _state["thread"] = t
        t.start()


def _claim(db: Session, limit: int) -> List[uuid.UUID]:
    """Take up to `limit` jobs that are due: queued ones, and running ones whose lease ran out (their server
    stopped). SKIP LOCKED lets several servers claim at once without taking the same job."""
    if limit <= 0:
        return []
    now = _now()
    rows = (db.query(PlanJob).filter(PlanJob.status.in_(("queued", "running")), PlanJob.run_after <= now)
            .order_by(PlanJob.created_at, PlanJob.part).with_for_update(skip_locked=True).limit(limit).all())
    for r in rows:
        r.status = "running"
        r.attempts = (r.attempts or 0) + 1
        r.run_after = now + datetime.timedelta(seconds=LEASE_SECONDS)
    db.commit()
    return [r.id for r in rows]


def _dispatch_forever() -> None:
    while ENABLED:
        try:
            with _state_lock:
                free = PARALLEL - _state["active"]
            if free > 0:
                db = worker_session()
                try:
                    ids = _claim(db, free)
                finally:
                    db.close()
                for job_id in ids:
                    with _state_lock:
                        _state["active"] += 1
                    _pool.submit(_run_and_release, job_id)
        except Exception as e:  # noqa: BLE001 - the database being briefly away must not stop the dispatcher
            log.warning("long-trip dispatcher: %s", e)
        _wake.wait(POLL_SECONDS)
        _wake.clear()


def _run_and_release(job_id) -> None:
    try:
        run_job(job_id)
    finally:
        with _state_lock:
            _state["active"] -= 1
        _wake.set()


def run_pending(max_rounds: int = 20) -> int:
    """Run every due job now, in this thread (tests; also a manual nudge). Returns how many ran."""
    ran = 0
    for _ in range(max_rounds):
        db = worker_session()
        try:
            ids = _claim(db, 100)
        finally:
            db.close()
        if not ids:
            break
        for job_id in ids:
            run_job(job_id)
            ran += 1
    return ran


def worker_session() -> Session:
    """A session for background work. Tests replace this to share their transaction."""
    from app.database import SessionLocal
    return SessionLocal()


def is_long(slots: dict) -> bool:
    return int(slots.get("days_count") or 0) >= regions.LONG_TRIP_DAYS


def route_for(slots: dict) -> List[regions.Segment]:
    """The trip's bases (the traveller's own list of places when they gave one, else mapped by area), cut
    into chunks of at most CHUNK_DAYS so every chunk is a quick request and they can all run at once."""
    days = int(slots["days_count"])
    cities = [c for c in (slots.get("cities") or []) if c]
    if len(cities) > 1:
        route = regions.explicit_route(cities, days)
    else:
        route = regions.plan_route(slots["destination"], days, slots.get("preferences"), state=slots["destination"])
    return chunked(route)


def _split(days: int, max_days: int) -> List[int]:
    n = -(-days // max_days)
    base, extra = divmod(days, n)
    return [base + (1 if j < extra else 0) for j in range(n)]


def chunked(route: List[regions.Segment], max_days: int = CHUNK_DAYS, first_days: int = FIRST_DAYS) -> List[regions.Segment]:
    """A base with more days than one chunk is planned as several chunks: same stay, no move between
    them, and its famous places shared out so the chunks don't all reach for the same ones. The very first
    chunk is the shortest: it's the one the traveller waits for."""
    out: List[regions.Segment] = []
    for k, seg in enumerate(route):
        if k == 0 and seg.days > first_days:
            sizes = [first_days] + _split(seg.days - first_days, max_days)
        else:
            sizes = _split(seg.days, max_days)
        n = len(sizes)
        day = seg.from_day
        for j, size in enumerate(sizes):
            out.append(regions.Segment(
                base=seg.base, area=seg.area, lat=seg.lat, lon=seg.lon, days=size, from_day=day, to_day=day + size - 1,
                transfer_km=seg.transfer_km if j == 0 else 0.0, highlights=(seg.highlights[j::n] or seg.highlights),
                continues=j > 0, siblings=n))
            day += size
    return out


def _budget_shares(slots: dict, route: List[regions.Segment]) -> List[float]:
    """Each part's budget: the trip's budget minus the moves between bases, shared by days; each later
    part also gets its own arrival move."""
    style = planner.budget_style(slots)
    people = int(slots.get("travellers") or 1)
    fares = [regions.transfer_fare(s.transfer_km, people, style) for s in route]
    pool = max(float(slots["budget_total"]) - sum(fares), float(slots["budget_total"]) * 0.6)
    days = sum(s.days for s in route) or 1
    return [round(pool * s.days / days + fares[i], -1) for i, s in enumerate(route)]


def part_slots(slots: dict, route: List[regions.Segment], i: int, share: float) -> dict:
    seg = route[i]
    region = slots["destination"]
    out = dict(slots)
    out.update(destination=seg.area, days_count=seg.days, budget_total=share, cities=None,
               final_segment=(i == len(route) - 1))
    start = slots.get("start_date")
    if start and start != dates.UNDECIDED:
        out["start_date"] = (dates.parse_iso(start) + datetime.timedelta(days=seg.from_day - 1)).isoformat()
    notes = ["This is part {} of {} of a {}-day trip across {}: days {}-{} of the trip, staying in {} and exploring {} "
             "and places within an easy day trip (about {} km).".format(
                 i + 1, len(route), slots["days_count"], region, seg.from_day, seg.to_day, seg.base, seg.base, regions.DAY_TRIP_KM)]
    if seg.siblings > 1:
        notes.append("{} is planned in {} parts that are written separately: stay at the FIRST hotel in the HOTEL candidate "
                     "list (the same stay all through {}), and focus on the places named below so the parts don't overlap."
                     .format(seg.base, seg.siblings, seg.base))
    if i > 0 and not seg.continues:
        prev = route[i - 1]
        fare = regions.transfer_fare(seg.transfer_km, int(slots.get("travellers") or 1), planner.budget_style(slots))
        notes.append("Day 1 of this part starts with the move from {} to {} (about {:.0f} km by road): put that as a morning "
                     "\"transport\" item (bus/train/cab) costing about {:.0f} rupees, then explore {} for the rest of the day."
                     .format(prev.base, seg.base, seg.transfer_km, fare, seg.base))
    if seg.highlights:
        notes.append("Well-known places here include: {}.".format(", ".join(seg.highlights[:6])))
    if slots.get("instructions"):
        notes.append(str(slots["instructions"]))
    out["instructions"] = " ".join(notes)
    return out


def _names(db: Session, trip_id) -> List[str]:
    rows = (db.query(ItineraryItem.place_name).join(Day, ItineraryItem.day_id == Day.id)
            .filter(Day.trip_id == trip_id, ItineraryItem.category.in_(("restaurant", "attraction"))).all())
    return [r[0] for r in rows]


def _segment_view(route: List[regions.Segment], i: int, status: str) -> dict:
    s = route[i]
    return {"index": i, "base": s.base, "area": s.area, "from_day": s.from_day, "to_day": s.to_day, "days": s.days,
            "transfer_km": s.transfer_km, "continues": s.continues, "siblings": s.siblings, "highlights": s.highlights,
            "status": status, "updated": time.time()}


def _save_part(db: Session, trip: Trip, plan: planner.ItineraryPlan, seg: regions.Segment) -> None:
    for d in plan.days:
        d.city = seg.base
    planner._insert_days(db, trip, plan, day_offset=seg.from_day)
    trip.plan_checks = list(trip.plan_checks or []) + [dict(c, day=(c["day"] + seg.from_day - 1) if c.get("day") else None)
                                                       for c in getattr(plan, "_checks", []) or []]


def _drop_repeats(plan: planner.ItineraryPlan, taken: List[str]) -> None:
    """Last resort when no unused place was left to swap in: a place already elsewhere in the trip is
    removed, as long as its day keeps another sight (or meal) - nothing ever appears twice."""
    seen = {planner.place_key(n) for n in taken}
    for d in plan.days:
        for it in list(d.items):
            if it.category not in ("restaurant", "attraction"):
                continue
            key = planner.place_key(it.place_name)
            same_kind = [x for x in d.items if x is not it and x.category == it.category]
            if key in seen and same_kind:
                d.items.remove(it)
                plan._checks.append({"day": d.day_number, "place": it.place_name,
                                     "problem": "Already elsewhere in the trip", "fix": "Removed from this day"})
            else:
                seen.add(key)


def _set_status(trip: Trip, i: int, status: str) -> None:
    build = dict(trip.build or {})
    segs = [dict(s) for s in build.get("segments", [])]
    if i < len(segs):
        segs[i].update(status=status, updated=time.time())
    build["segments"] = segs
    states = {s["status"] for s in segs}
    build["status"] = "ready" if states == {"ready"} else ("building" if "planning" in states else "partial")
    trip.build = build


def start(db: Session, trip: Trip, slots: dict, route: List[regions.Segment], user_id,
          day_offset: int = 0, avoid: Optional[List[str]] = None) -> planner.ItineraryPlan:
    """Plan the first chunk now (the caller shows it straight away) and every other chunk in the background,
    all at once. `day_offset`: days already on the trip that stay as they are (a replan after the trip began)."""
    if day_offset:
        for s in route:
            s.from_day += day_offset
            s.to_day += day_offset
    shares = _budget_shares(slots, route)
    for i in range(1, len(route)):  # the other bases' Google lookups run while the first part is written
        planner.prefetch(part_slots(slots, route, i, shares[i]))
    first = planner.create_plan(part_slots(slots, route, 0, shares[0]), avoid=avoid)
    # planned first, then written: the days being rebuilt are removed only once there's something to replace them
    for d in db.query(Day).filter(Day.trip_id == trip.id, Day.day_number > day_offset).all():
        db.delete(d)
    db.flush()
    earlier = [r[0] for r in db.query(Day.city).filter(Day.trip_id == trip.id, Day.day_number <= day_offset)
               .order_by(Day.day_number).all()] if day_offset else []
    trip.cities = list(dict.fromkeys([c for c in earlier if c] + [s.base for s in route]))
    # any background work for the trip's old plan is dropped: its parts would no longer fit
    db.query(PlanJob).filter(PlanJob.trip_id == trip.id, PlanJob.status.in_(("queued", "running"))).delete(synchronize_session=False)
    trip.build = {"status": "building" if len(route) > 1 else "ready", "region": slots.get("region") or slots["destination"],
                  "gen": uuid.uuid4().hex,
                  "segments": [_segment_view(route, i, "ready" if i == 0 else "planning") for i in range(len(route))]}
    if not day_offset:
        trip.plan_checks = []
    _save_part(db, trip, first, route[0])
    trip.status = "active"
    db.flush()
    for i in range(1, len(route)):
        enqueue(db, trip, slots, route, i, shares[i], user_id)
    return first


def run_job(job_id) -> None:
    """Plan one part, make sure nothing repeats, save it - and mark the job done in the same commit, so a
    part is never saved twice or lost. A failure is put back in the queue once, then marked failed."""
    db = worker_session()
    try:
        job = db.query(PlanJob).filter(PlanJob.id == job_id).first()
        if job is None or job.status != "running":
            return
        trip_id, user_id, i, attempts = job.trip_id, job.user_id, job.part, job.attempts
        p = job.payload
        avoid = _names(db, trip_id)  # whatever's already in the trip
    finally:
        db.close()
    slots, share, gen = p["slots"], float(p["share"]), p.get("gen")
    route = [regions.Segment(**s) for s in p["route"]]
    seg = route[i]
    try:
        if attempts > MAX_ATTEMPTS + 1:
            raise RuntimeError("stopped more than once while planning")  # e.g. it keeps taking its server down
        with usage.acting_as(user_id, "plan"):
            plan = planner.create_plan(part_slots(slots, route, i, share), avoid=avoid)
        with _lock_for(trip_id):  # one part saves at a time: the repeat check sees every earlier part
            db = worker_session()
            try:
                trip = db.query(Trip).filter(Trip.id == trip_id).with_for_update().first()
                job = db.query(PlanJob).filter(PlanJob.id == job_id).with_for_update().first()
                if trip is None or job is None:
                    return  # the trip was deleted, or replanned, meanwhile
                job.status = "done"
                if (trip.build or {}).get("gen") != gen:
                    job.last_error = "superseded by a newer plan"
                elif db.query(Day.id).filter(Day.trip_id == trip_id, Day.day_number.between(seg.from_day, seg.to_day)).first():
                    job.last_error = "already saved"
                else:
                    taken = _names(db, trip_id)
                    planner.repair_plan(plan, part_slots(slots, route, i, share), taken)
                    _drop_repeats(plan, taken)
                    _save_part(db, trip, plan, seg)
                    _set_status(trip, i, "ready")
                db.commit()
            finally:
                db.close()
        _notify(user_id, trip_id)
    except Exception as e:  # noqa: BLE001 - a part must never take the server down; it's marked and retryable
        log.warning("long trip %s: part %d (%s) failed on try %d: %s", trip_id, i + 1, seg.base, attempts, e)
        final = False
        db = worker_session()
        try:
            trip = db.query(Trip).filter(Trip.id == trip_id).with_for_update().first()
            job = db.query(PlanJob).filter(PlanJob.id == job_id).with_for_update().first()
            if job is not None:
                job.last_error = str(e)[:300]
                if job.attempts < MAX_ATTEMPTS:
                    job.status, job.run_after = "queued", _now()
                else:
                    final = True
                    job.status = "failed"
                    if trip is not None and (trip.build or {}).get("gen") == gen:
                        _set_status(trip, i, "failed")
            db.commit()
        finally:
            db.close()
        if final:
            _notify(user_id, trip_id)
        else:
            wake()


def _notify(user_id, trip_id) -> None:
    from app.services.realtime import hub
    hub.publish([user_id], {"type": "trip_updated", "trip_id": str(trip_id)})


def view(trip: Trip) -> Optional[dict]:
    """The build state for the trip page, with parts stuck after a server restart shown as retryable."""
    build = trip.build
    if not build:
        return None
    segs = [dict(s) for s in build.get("segments", [])]
    for s in segs:
        if s["status"] == "planning" and time.time() - float(s.get("updated") or 0) > STALE_MINUTES * 60:
            s["status"] = "failed"
    states = {s["status"] for s in segs}
    status = "ready" if states == {"ready"} else ("building" if "planning" in states else "partial")
    return {"status": status, "region": build.get("region"), "segments": segs}


class StillPlanning(Exception):
    """A change that needs the whole trip, asked for while some of its days are still being planned."""


def busy_message(trip: Trip, day: Optional[int] = None) -> Optional[str]:
    """What to tell a traveller who changes a long trip before it's all planned (None when it's fine).
    With `day`: only that day matters (days already planned can be edited while the rest are built)."""
    current = view(trip)
    if not current or current["status"] == "ready":
        return None
    waiting = [s for s in current["segments"] if s["status"] != "ready"]
    if day is not None:
        hit = next((s for s in waiting if s["from_day"] <= day <= s["to_day"]), None)
        if hit is None:
            return None
        if hit["status"] == "failed":
            return "Day {} couldn't be planned. Tap \"Try again\" on the trip page first.".format(day)
        return "Day {} is still being planned - it'll be ready in a minute or two, then you can change it.".format(day)
    if any(s["status"] == "failed" for s in waiting):
        return "Some days of this trip couldn't be planned. Tap \"Try again\" on the trip page first, then change the trip."
    lo, hi = min(s["from_day"] for s in waiting), max(s["to_day"] for s in waiting)
    span = "day {}".format(lo) if lo == hi else "days {}-{}".format(lo, hi)
    return ("Ava is still planning {}. You can change the whole trip as soon as they're ready (usually a minute or two); "
            "the days already planned can be edited now.".format(span))


def retry(db: Session, trip: Trip, slots: dict, user_id) -> int:
    """Plan again every part that failed. Returns how many were restarted."""
    current = view(trip) or {}
    failed = [s for s in current.get("segments", []) if s["status"] == "failed"]
    if not failed:
        return 0
    route = [regions.Segment(base=s["base"], area=s["area"], lat=0.0, lon=0.0, days=s["days"], from_day=s["from_day"],
                             to_day=s["to_day"], transfer_km=s.get("transfer_km") or 0.0, highlights=s.get("highlights") or [],
                             continues=bool(s.get("continues")), siblings=int(s.get("siblings") or 1)) for s in current["segments"]]
    shares = _budget_shares(slots, route)
    parts = [s["index"] for s in failed]
    db.query(PlanJob).filter(PlanJob.trip_id == trip.id, PlanJob.part.in_(parts)).delete(synchronize_session=False)
    for i in parts:
        _set_status(trip, i, "planning")
        enqueue(db, trip, slots, route, i, shares[i], user_id)
    db.commit()
    return len(failed)


def slots_of(trip: Trip) -> dict:
    """The planning inputs of an existing trip (for a retry)."""
    return {"destination": (trip.build or {}).get("region") or trip.destination, "budget_total": float(trip.budget_total),
            "days_count": trip.days_count, "preferences": trip.preferences or [], "diet": trip.diet,
            "travellers": trip.travellers or 1, "start_date": trip.start_date.isoformat() if trip.start_date else None,
            "cities": None}
