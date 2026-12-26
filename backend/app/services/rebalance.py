"""Automatic mid-trip budget rebalancing.

The itinerary is generated once up front against the full budget. As the trip actually happens, real
spending can diverge from the estimate. After every action that could change that picture (logging an
expense, marking a place visited), we check: can the money that's left still cover the days that haven't
happened yet, as currently planned? If not, we regenerate ONLY the not-yet-started days against whatever
budget is actually left, and leave every already-started day completely untouched.

"Already started" is inferred, not tracked explicitly. A day counts as started once the user has ticked at
least one of its places visited, and - when the trip has real dates - also once its calendar date is in the
past (that day is over, whether or not anything was ticked). Today itself stays editable until something on
it is ticked. The first day that has not started, and every day after it, is "remaining" and eligible to be
rebuilt. If nothing has started yet, every day is still "remaining".
"""
import logging
from typing import List, Optional

from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.day import Day
from app.models.expense import Expense
from app.models.itinerary_item import ItineraryItem
from app.models.trip import Trip
from app.services import dates, planner
from app.services.itinerary_view import spend_total

log = logging.getLogger(__name__)

# A replan is only worth doing if the shortfall is material - avoids rebuilding the
# remaining days over a shortfall of a few rupees from rounding.
MIN_SHORTFALL = 1.0
# The planner requires a positive budget; an exhausted or negative balance still gets this much
# to work with (realistically close to "free attractions only" for the remaining days).
MIN_REPLAN_BUDGET = 50.0


class RebalanceNotice(BaseModel):
    rebalanced: bool
    message: str
    days_from: Optional[int] = None
    days_to: Optional[int] = None



def _ordered_unique(values) -> list:
    """Cities still ahead on a multi-city trip, in visiting order."""
    out = []
    for v in values:
        if v and v not in out:
            out.append(v)
    return out

def _spent_by_item(db: Session, item_ids) -> dict:
    if not item_ids:
        return {}
    return {iid: float(total) for iid, total in db.query(Expense.itinerary_item_id, func.sum(Expense.amount))
            .filter(Expense.itinerary_item_id.in_(item_ids)).group_by(Expense.itinerary_item_id)}


def unpaid_planned(db: Session, day_ids, trip_id=None) -> float:
    """What the plan still expects to pay on these days. A stop you've logged spending for counts as
    paid (only any part above what you paid is still due). A stay is one thing across all its nights,
    on the whole trip: paying the whole stay on night 1 covers the later nights too. Counting a paid stop
    again as still-to-pay would make the trip look short of money when it isn't."""
    items = db.query(ItineraryItem).filter(ItineraryItem.day_id.in_(day_ids)).all() if day_ids else []
    spent = _spent_by_item(db, [i.id for i in items])
    owed = 0.0
    stays = {}
    for i in items:
        if i.category == "hotel":
            stays.setdefault(planner.place_key(i.place_name), []).append(i)
        else:
            owed += max(0.0, float(i.estimated_cost) - spent.get(i.id, 0.0))
    if stays:
        everywhere = items
        if trip_id is not None:  # the same stay's nights on every day of the trip, and what was paid on any of them
            everywhere = (db.query(ItineraryItem).join(Day, ItineraryItem.day_id == Day.id)
                          .filter(Day.trip_id == trip_id, ItineraryItem.category == "hotel").all())
        all_spent = _spent_by_item(db, [i.id for i in everywhere])
        for key, nights in stays.items():
            whole = [i for i in everywhere if planner.place_key(i.place_name) == key] or nights
            still_due = max(0.0, sum(float(i.estimated_cost) for i in whole) - sum(all_spent.get(i.id, 0.0) for i in whole))
            owed += min(still_due, sum(float(i.estimated_cost) for i in nights))
    return owed


def _paid_through(db: Session, trip: Trip) -> int:
    """Highest day with spending logged against one of its stops - a booked stay or prepaid ticket is a
    commitment, so those days are never rewritten (and the spend never loses its stop)."""
    row = (db.query(func.max(Day.day_number))
           .join(ItineraryItem, ItineraryItem.day_id == Day.id)
           .join(Expense, Expense.itinerary_item_id == ItineraryItem.id)
           .filter(Day.trip_id == trip.id).scalar())
    return int(row or 0)


def started_through(db: Session, trip: Trip) -> int:
    """Highest day number that has started (0 = nothing has started). Those days are never rewritten."""
    visited = (
        db.query(func.max(Day.day_number))
        .join(ItineraryItem, ItineraryItem.day_id == Day.id)
        .filter(Day.trip_id == trip.id, ItineraryItem.visited.is_(True))
        .scalar()
    )
    last_day = db.query(func.max(Day.day_number)).filter(Day.trip_id == trip.id).scalar() or 0
    past = min(dates.days_elapsed(trip.start_date), int(last_day))
    return max(int(visited or 0), past)


def maybe_rebalance(db: Session, trip: Trip) -> Optional[RebalanceNotice]:
    """Checks feasibility and, if needed, rebuilds the remaining days in place. Does not commit -
    the caller's existing commit (for the expense/visit that triggered this) covers it too."""
    if (trip.build or {}).get("status") == "building":
        return None  # a long trip's later parts are still being planned: nothing to rebalance yet
    last_started = max(started_through(db, trip), _paid_through(db, trip))
    remaining_days: List[Day] = (
        db.query(Day).filter(Day.trip_id == trip.id, Day.day_number > last_started).order_by(Day.day_number).all()
    )
    if not remaining_days:
        return None  # trip is finished, has no itinerary yet, or everything ahead is already paid for

    remaining_day_ids = [d.id for d in remaining_days]
    remaining_planned_cost = unpaid_planned(db, remaining_day_ids, trip.id)
    remaining_actual_budget = float(trip.budget_total) - spend_total(db, trip.id)

    shortfall = remaining_planned_cost - remaining_actual_budget
    if shortfall <= MIN_SHORTFALL:
        return None  # what's left still covers the plan as it stands

    from_day = remaining_days[0].day_number
    to_day = remaining_days[-1].day_number
    target_budget = max(remaining_actual_budget, MIN_REPLAN_BUDGET)

    slots = {
        "destination": trip.destination,
        "budget_total": target_budget,
        "days_count": len(remaining_days),
        "preferences": trip.preferences or [],
        "diet": trip.diet,
        "travellers": trip.travellers or 1,
        "cities": _ordered_unique(d.city for d in remaining_days) if trip.cities else None,
        "start_date": (dates.day_date(trip.start_date, from_day).isoformat() if trip.start_date else None),
        "instructions": (
            "The traveller has overspent on earlier days of this same trip, so money for these remaining days "
            "is very tight. Prioritise free and low-cost options and keep quality reasonable."
        ),
    }

    from fastapi import HTTPException
    from app.services import usage
    try:
        usage.allow(db, trip.user_id, "plan")  # a rebuild is a paid planner call: same daily limit as a new plan
    except HTTPException:
        return RebalanceNotice(
            rebalanced=False,
            message=("Heads up: your remaining budget (₹{:.0f}) won't cover Days {}-{} as planned (est. ₹{:.0f}). "
                     "You've used today's plan rebuilds, so adjust a few stops yourself or try again tomorrow.").format(
                remaining_actual_budget, from_day, to_day, remaining_planned_cost),
            days_from=from_day, days_to=to_day)
    try:
        avoid = planner.trip_avoid(db, trip, before_day=from_day)
        db.commit()  # don't hold a database connection open through the slow planner call
        with usage.acting_as(trip.user_id, "plan"):
            plan = planner.create_plan(slots, avoid=avoid)
    except planner.PlanError:
        log.warning("rebalance: could not replan days %s-%s for trip %s within %.0f", from_day, to_day, trip.id, target_budget)
        return RebalanceNotice(
            rebalanced=False,
            message=(
                "Heads up: your remaining budget (₹{:.0f}) isn't enough to cover Days {}-{} as planned "
                "(est. ₹{:.0f}), and I couldn't find a cheaper plan that still works. You may want to add "
                "budget or adjust the plan yourself."
            ).format(remaining_actual_budget, from_day, to_day, remaining_planned_cost),
            days_from=from_day,
            days_to=to_day,
        )

    planner.replace_days_from(db, trip, plan, from_day_number=from_day)
    db.flush()
    new_total = planner.plan_total(plan)
    unchanged_note = " Days 1-{} are unchanged.".format(last_started) if last_started > 0 else ""
    return RebalanceNotice(
        rebalanced=True,
        message=(
            "Heads up: your remaining budget (₹{:.0f}) couldn't cover Days {}-{} as originally planned "
            "(est. ₹{:.0f}), so I've automatically updated those days to fit (new est. ₹{:.0f})."
        ).format(remaining_actual_budget, from_day, to_day, remaining_planned_cost, new_total)
        + unchanged_note,
        days_from=from_day,
        days_to=to_day,
    )
