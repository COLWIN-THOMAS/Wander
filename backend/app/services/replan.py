"""User-requested replans (Adjust plan screen, "change my plan" in chat) that never rewrite finished days.

If nothing has started yet this is a full rebuild, exactly as before. Once some days have started (a place
ticked visited, or the day's calendar date has passed) those days are frozen: only the days after them are
regenerated, against the budget that is actually left and the number of days that are actually left.
"""
from typing import List, Optional

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.day import Day
from app.models.trip import Trip
from app.schemas.trip import clean_preferences
from app.services import dates, longtrip, planner, regions
from app.services.itinerary_view import spend_total
from app.services.rebalance import MIN_REPLAN_BUDGET, started_through


class ReplanResult(BaseModel):
    plan_total: float
    budget_total: float
    locked_days: int  # days 1..locked_days were left untouched


def apply_changes(
    db: Session,
    trip: Trip,
    budget_total: Optional[float] = None,
    days_count: Optional[int] = None,
    preferences: Optional[List[str]] = None,
    instructions: Optional[str] = None,
) -> ReplanResult:
    """Plans first, then writes; raises planner.PlanError / llm.LLMUnavailable before anything is modified.
    Caller commits."""
    busy = longtrip.busy_message(trip)
    if busy:
        raise longtrip.StillPlanning(busy)
    new_budget = budget_total or float(trip.budget_total)
    new_days = days_count or trip.days_count
    new_prefs = clean_preferences(preferences) if preferences is not None else (trip.preferences or [])
    locked = started_through(db, trip)

    slots = {
        "destination": trip.destination,
        "budget_total": new_budget,
        "days_count": new_days,
        "preferences": new_prefs,
        "diet": trip.diet,
        "travellers": trip.travellers or 1,
        "cities": trip.cities,
        "instructions": instructions,
        "start_date": trip.start_date.isoformat() if trip.start_date else None,
    }

    if new_days - locked >= regions.LONG_TRIP_DAYS:
        result = _apply_long(db, trip, slots, new_budget, new_days, new_prefs, locked)
        if result is not None:
            return result

    if locked == 0:
        avoid = planner.trip_avoid(db, trip)
        db.commit()  # don't hold a database connection open through the slow Google/Claude calls
        plan = planner.create_plan(slots, avoid=avoid)
        trip.budget_total, trip.days_count, trip.preferences = new_budget, new_days, new_prefs
        planner.save_plan(db, trip, plan)
        db.flush()
        return ReplanResult(plan_total=planner.plan_total(plan), budget_total=new_budget, locked_days=0)

    remaining_days = new_days - locked
    if remaining_days < 1:
        raise planner.PlanError(
            "The first {} day(s) have already started, so the trip can't be shorter than that. "
            "Choose at least {} days.".format(locked, locked + 1),
            public=True,
        )
    left = new_budget - spend_total(db, trip.id)
    slots["days_count"] = remaining_days
    slots["budget_total"] = max(left, MIN_REPLAN_BUDGET)
    slots["start_date"] = dates.day_date(trip.start_date, locked + 1).isoformat() if trip.start_date else None
    if trip.cities:
        # only the places still ahead: the started days already cover the earlier ones
        last_city = db.query(Day.city).filter(Day.trip_id == trip.id, Day.day_number == locked).scalar()
        start = next((i for i, c in enumerate(trip.cities) if last_city and c.lower() == last_city.lower()), 0)
        slots["cities"] = trip.cities[start:]
    avoid = planner.trip_avoid(db, trip, before_day=locked + 1)
    db.commit()  # don't hold a database connection open through the slow Google/Claude calls
    plan = planner.create_plan(slots, avoid=avoid)

    trip.budget_total, trip.days_count, trip.preferences = new_budget, new_days, new_prefs
    planner.replace_days_from(db, trip, plan, from_day_number=locked + 1)
    db.flush()
    return ReplanResult(plan_total=planner.plan_total(plan), budget_total=new_budget, locked_days=locked)


def _apply_long(db: Session, trip: Trip, slots: dict, new_budget: float, new_days: int, new_prefs: List[str],
                locked: int) -> Optional[ReplanResult]:
    """A long trip (or what's left of it) is rebuilt the fast way: mapped into bases again for the new
    number of days, the first chunk planned now and the rest in the background, all at once. Started days
    stay exactly as they are. None if the region can't be mapped (then it's replanned in one go)."""
    if locked and new_days - locked < 1:
        return None
    region = (trip.build or {}).get("region")
    long_slots = dict(slots, days_count=new_days - locked, region=region or trip.destination)
    if region:  # map the region again for the new length, rather than reusing the old bases
        long_slots.update(destination=region, cities=None)
    if locked:
        long_slots["budget_total"] = max(new_budget - spend_total(db, trip.id), MIN_REPLAN_BUDGET)
    route = longtrip.route_for(long_slots)
    if len(route) < 2:
        return None
    avoid = planner.trip_avoid(db, trip, before_day=locked + 1) if locked else planner.trip_avoid(db, trip)
    db.commit()  # don't hold a database connection open through the slow Google/Claude calls
    trip.budget_total, trip.days_count, trip.preferences = new_budget, new_days, new_prefs
    first = longtrip.start(db, trip, long_slots, route, trip.user_id, day_offset=locked, avoid=avoid)
    # the chunk's days replace everything from the first rebuilt day on (started days are untouched)
    db.flush()
    return ReplanResult(plan_total=planner.plan_total(first), budget_total=new_budget, locked_days=locked)
