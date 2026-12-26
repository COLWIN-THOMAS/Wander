import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_owned_trip
from app.models.day import Day
from app.models.expense import Expense
from app.models.itinerary_item import ItineraryItem
from app.models.trip import Trip
from app.schemas.tracker import (
    ExpenseCreate,
    ExpenseLogResponse,
    ExpenseOut,
    TrackerSummary,
    VisitResult,
    VisitUpdate,
)
from app.services import rebalance, split
from app.services.itinerary_view import spend_total

router = APIRouter(prefix="/tracker", tags=["tracker"])


def _trip_item(db: Session, trip_id: uuid.UUID, item_id: uuid.UUID):
    return (
        db.query(ItineraryItem)
        .join(Day, ItineraryItem.day_id == Day.id)
        .filter(ItineraryItem.id == item_id, Day.trip_id == trip_id)
        .first()
    )


def _item_view(db: Session, item: ItineraryItem) -> dict:
    actual = db.query(func.sum(Expense.amount)).filter(Expense.itinerary_item_id == item.id).scalar()
    return {
        "id": item.id,
        "place_name": item.place_name,
        "category": item.category,
        "estimated_cost": float(item.estimated_cost),
        "actual_cost": float(actual or 0),
        "visited": item.visited,
        "order_in_day": item.order_in_day,
        "notes": item.notes,
        "time_slot": item.time_slot,
    }


@router.post("/{trip_id}/visit", response_model=VisitResult)
def mark_visited(payload: VisitUpdate, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    item = _trip_item(db, trip.id, payload.itinerary_item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Itinerary item not found for this trip")
    item.visited = payload.visited
    db.flush()

    # Visiting a place can shift which days count as "already started", which can itself
    # change whether the remaining days still fit the remaining budget.
    notice = rebalance.maybe_rebalance(db, trip)
    db.commit()

    view = _item_view(db, item)
    view["itinerary_notice"] = notice
    return view


@router.post("/{trip_id}/expense", response_model=ExpenseLogResponse, status_code=201)
def log_expense(payload: ExpenseCreate, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    if payload.itinerary_item_id and not _trip_item(db, trip.id, payload.itinerary_item_id):
        raise HTTPException(status_code=404, detail="Itinerary item not found for this trip")
    payer = split.resolve(trip, payload.paid_by)
    if payer is None:
        raise HTTPException(status_code=422, detail="{} isn't on this trip".format(payload.paid_by))
    among = None
    if payload.split_between:
        among = [split.resolve(trip, n) for n in payload.split_between]
        if None in among:
            raise HTTPException(status_code=422, detail="Everyone splitting the cost must be on this trip")
        among = list(dict.fromkeys(among))

    expense = Expense(
        trip_id=trip.id,
        amount=payload.amount,
        category=(payload.note or payload.category),
        itinerary_item_id=payload.itinerary_item_id,
        paid_by=None if payer == split.ME else payer,
        split_between=among,
    )
    db.add(expense)
    db.flush()

    notice = rebalance.maybe_rebalance(db, trip)
    db.commit()
    db.refresh(expense)

    total = spend_total(db, trip.id)
    return {
        "expense": expense,
        "spend_total": total,
        "budget_remaining": float(trip.budget_total) - total,
        "itinerary_notice": notice,
    }


@router.get("/{trip_id}/expenses", response_model=List[ExpenseOut])
def list_expenses(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    return db.query(Expense).filter(Expense.trip_id == trip.id).order_by(Expense.logged_at.desc()).all()


@router.delete("/{trip_id}/expense/{expense_id}", status_code=204)
def delete_expense(expense_id: uuid.UUID, trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    expense = db.query(Expense).filter(Expense.id == expense_id, Expense.trip_id == trip.id).first()
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    db.delete(expense)
    db.commit()


@router.get("/{trip_id}", response_model=TrackerSummary)
def tracker_summary(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    total = spend_total(db, trip.id)
    budget = float(trip.budget_total)

    counts = (
        db.query(func.count(ItineraryItem.id), func.count(ItineraryItem.id).filter(ItineraryItem.visited.is_(True)))
        .join(Day, ItineraryItem.day_id == Day.id)
        .filter(Day.trip_id == trip.id)
        .one()
    )
    # group in SQL by the raw category (one bound expression), fold "no category" into "other" here
    by_category = {}
    for category, amount in (
        db.query(Expense.category, func.sum(Expense.amount)).filter(Expense.trip_id == trip.id).group_by(Expense.category).all()
    ):
        key = category or "other"
        by_category[key] = by_category.get(key, 0) + amount
    by_category = list(by_category.items())
    return {
        "spend_total": total,
        "budget_total": budget,
        "remaining": budget - total,
        "percent_used": round(total / budget * 100, 1) if budget > 0 else 0.0,
        "items_total": counts[0],
        "items_visited": counts[1],
        "spent_by_category": {cat: float(amt) for cat, amt in by_category},
    }
