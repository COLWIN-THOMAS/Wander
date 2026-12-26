"""The read-only plan other people see: through a share link, or as a member of the trip's group.

A share link is for anyone, so it never shows money (except on sample trips). Trip-group members are
the people actually travelling, so they also see what the plan costs and each person's share - but
never the planner's own spending log."""
from sqlalchemy.orm import Session

from app.models.trip import Trip
from app.models.user import User
from app.services import dates, samples
from app.services.itinerary_view import load_days

ITEM_FIELDS = ("place_name", "category", "time_slot", "notes", "visited", "lat", "lon", "photo", "photo_author")


def plan_view(db: Session, trip: Trip, *, for_group: bool = False) -> dict:
    owner = db.get(User, trip.user_id)
    days = load_days(db, trip.id)
    sample = samples.is_sample(db, trip)
    total = round(sum(i["estimated_cost"] for d in days for i in d["items"]))
    travellers = trip.travellers or 1
    show_cost = sample or for_group
    return {
        "traveller": None if sample else ((owner.name or "").split(" ")[0] or None if owner else None),
        "sample": sample,
        "estimated_total": total if show_cost else None,
        "per_person": round(total / travellers) if for_group else None,
        "destination": trip.destination,
        "cities": trip.cities,
        "days_count": trip.days_count,
        "start_date": trip.start_date,
        "end_date": dates.end_date(trip.start_date, trip.days_count),
        "diet": trip.diet,
        "travellers": travellers,
        "preferences": trip.preferences,
        "days": [
            {"day_number": d["day_number"], "date": d["date"], "city": d["city"],
             "items": [{k: i[k] for k in ITEM_FIELDS} for i in d["items"]]}
            for d in days
        ],
    }
