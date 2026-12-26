"""Notifications API (/notifications)."""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models.user import User
from app.services import notifications

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def listing(cursor: Optional[str] = Query(None, max_length=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return notifications.listing(db, user.id, cursor)


@router.get("/unread")
def unread(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"unread": notifications.unread_count(db, user.id)}


@router.post("/read")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notifications.mark_all_read(db, user.id)
    db.commit()
    return {"ok": True}
