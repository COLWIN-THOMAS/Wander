"""Moderation API (/admin/*): only accounts with is_admin. Everyone else gets a 404, as if it didn't exist."""
import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_admin
from app.models.user import User
from app.services import moderation, social

router = APIRouter(prefix="/admin", tags=["admin"])


class Resolve(BaseModel):
    action: Literal["dismiss", "hide", "suspend"]
    reason: Optional[str] = Field(default=None, max_length=300)


class Suspend(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.get("/reports")
def reports(status: Literal["open", "actioned", "dismissed"] = "open", admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    return {"reports": moderation.queue(db, status)}


@router.post("/reports/{report_id}")
def resolve(report_id: uuid.UUID, payload: Resolve, admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    moderation.resolve(db, admin, report_id, payload.action, payload.reason)
    db.commit()
    return {"ok": True}


@router.post("/posts/{post_id}/hide")
def hide(post_id: uuid.UUID, admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    moderation.hide_post(db, admin, post_id)
    db.commit()
    return {"ok": True}


@router.post("/posts/{post_id}/unhide")
def unhide(post_id: uuid.UUID, admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    moderation.unhide_post(db, post_id)
    db.commit()
    return {"ok": True}


def _user_by_username(db: Session, username: str) -> uuid.UUID:
    from app.models.social import Profile
    p = db.query(Profile).filter(Profile.username == social.normalize_username(username)).first()
    if p is None:
        raise HTTPException(status_code=404, detail="No such traveller.")
    return p.user_id


@router.post("/users/{username}/suspend")
def suspend(username: str, payload: Suspend, admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    moderation.suspend(db, admin, _user_by_username(db, username), payload.reason)
    db.commit()
    return {"ok": True}


@router.post("/users/{username}/unsuspend")
def unsuspend(username: str, admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    moderation.unsuspend(db, _user_by_username(db, username))
    db.commit()
    return {"ok": True}


@router.get("/metrics")
def metrics(days: int = 30, admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    """The numbers: funnel, plans, destinations, budgets, AI cost, activity, price reports."""
    from app.services import analytics
    return analytics.metrics(db, max(1, min(days, 365)))
