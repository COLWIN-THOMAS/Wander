"""Read-only views anyone with a share link can open - no login, and no budget or spending shown."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.trip import Trip
from app.services import samples, trip_view

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/samples")
def sample_trips(db: Session = Depends(get_db)):
    """Ready-made example plans for the landing page. No login."""
    return {"samples": samples.list_samples(db)}


@router.get("/trips/{token}")
def shared_trip(token: str, db: Session = Depends(get_db)):
    if not (16 <= len(token) <= 64):
        raise HTTPException(status_code=404, detail="This link doesn't exist or was turned off")
    trip = db.query(Trip).filter(Trip.share_token == token).first()
    if trip is None:
        raise HTTPException(status_code=404, detail="This link doesn't exist or was turned off")
    return trip_view.plan_view(db, trip)
