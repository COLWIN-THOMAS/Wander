"""The travel community API: profiles, follows, posts, feed, likes, comments, search, blocks, reports.
Rules live in services/social.py; this file only maps HTTP to them."""
import uuid
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models.user import User
from app.services import media_processing as mp
from app.services import analytics
from app.services import social as s

router = APIRouter(prefix="/social", tags=["social"])


class ProfileCreate(BaseModel):
    username: str = Field(min_length=3, max_length=31)
    display_name: str = Field(min_length=1, max_length=50)
    adult_confirmed: bool
    bio: Optional[str] = Field(default=None, max_length=300)
    home_city: Optional[str] = Field(default=None, max_length=80)
    travel_styles: Optional[List[str]] = Field(default=None, max_length=12)
    is_private: bool = False


class ProfileUpdate(BaseModel):
    username: Optional[str] = Field(default=None, min_length=3, max_length=31)
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    bio: Optional[str] = Field(default=None, max_length=300)
    home_city: Optional[str] = Field(default=None, max_length=80)
    travel_styles: Optional[List[str]] = Field(default=None, max_length=12)
    is_private: Optional[bool] = None


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


class ReportCreate(BaseModel):
    target_type: Literal["user", "post", "comment"]
    target_id: Optional[uuid.UUID] = None
    username: Optional[str] = None  # for target_type "user"
    reason: str
    details: Optional[str] = Field(default=None, max_length=1000)


# ------------------------------------------------------------------ my profile

@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = s.my_profile(db, user.id)
    if p is None:
        return {"profile": None, "suggested_username": _suggest(db, user)}
    return {"profile": s.profile_view(db, user.id, p)}


def _suggest(db: Session, user: User) -> Optional[str]:
    base = "".join(ch for ch in (user.name or user.email.split("@")[0]).lower() if ch.isalnum() or ch in "._")[:24].strip(".") or "traveller"
    base = base if len(base) >= 3 else base + "_travels"
    for n in range(0, 50):
        cand = base if n == 0 else "{}{}".format(base, n)
        if not s.username_problem(cand) and not s.by_username(db, cand):
            return cand
    return None


@router.post("/profile", status_code=201)
def create_profile(payload: ProfileCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = s.create_profile(db, user, payload.model_dump())
    db.commit()
    return {"profile": s.profile_view(db, user.id, p)}


@router.patch("/profile")
def update_profile(payload: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = s.update_profile(db, s.require_profile(db, user.id), payload.model_dump(exclude_unset=True))
    db.commit()
    return {"profile": s.profile_view(db, user.id, p)}


@router.put("/profile/avatar")
def set_avatar(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        p = s.set_avatar(db, s.require_profile(db, user.id), file)
    except mp.MediaError as e:
        raise HTTPException(status_code=422, detail=str(e))
    db.commit()
    return {"profile": s.profile_view(db, user.id, p)}


@router.get("/usernames/{name}")
def username_available(name: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = s.normalize_username(name)
    problem = s.username_problem(n)
    taken = s.by_username(db, n)
    return {"username": n, "available": not problem and (taken is None or taken.user_id == user.id), "problem": problem}


# ------------------------------------------------------------------ people

@router.get("/search")
def search(q: str = Query("", max_length=40), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"people": s.search(db, user.id, q)}


@router.get("/users/{username}")
def profile(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"profile": s.profile_view(db, user.id, s.visible_profile(db, user.id, username))}


@router.get("/users/{username}/posts")
def profile_posts(username: str, cursor: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return s.profile_posts(db, user.id, s.visible_profile(db, user.id, username), cursor)


@router.get("/users/{username}/{which}")
def people(username: str, which: Literal["followers", "following"], user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"people": s.people(db, user.id, s.visible_profile(db, user.id, username), which)}


@router.post("/users/{username}/follow")
def follow(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s.require_profile(db, user.id)
    status = s.follow(db, user.id, s.visible_profile(db, user.id, username))
    db.commit()
    return {"follow_status": status}


@router.delete("/users/{username}/follow")
def unfollow(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s.unfollow(db, user.id, s.visible_profile(db, user.id, username))
    db.commit()
    return {"follow_status": None}


@router.get("/follow-requests")
def follow_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"people": s.follow_requests(db, user.id)}


@router.post("/follow-requests/{username}")
def accept_request(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s.answer_request(db, user.id, s.visible_profile(db, user.id, username), accept=True)
    db.commit()
    return {"ok": True}


@router.delete("/follow-requests/{username}")
def decline_request(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s.answer_request(db, user.id, s.visible_profile(db, user.id, username), accept=False)
    db.commit()
    return {"ok": True}


@router.delete("/followers/{username}")
def remove_follower(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s.remove_follower(db, user.id, s.visible_profile(db, user.id, username))
    db.commit()
    return {"ok": True}


@router.post("/users/{username}/block")
def block(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = s.by_username(db, username)
    if target is None:
        raise s.NOT_FOUND
    s.block(db, user.id, target)
    db.commit()
    return {"blocked": True}


@router.delete("/users/{username}/block")
def unblock(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = s.by_username(db, username)
    if target is None:
        raise s.NOT_FOUND
    s.unblock(db, user.id, target)
    db.commit()
    return {"blocked": False}


@router.get("/blocks")
def blocks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"people": s.blocked_list(db, user.id)}


# ------------------------------------------------------------------ posts

@router.post("/posts", status_code=201)
def create_post(
    files: List[UploadFile] = File(...),
    caption: Optional[str] = Form(None, max_length=s.MAX_CAPTION),
    place: Optional[str] = Form(None, max_length=120),
    trip_id: Optional[uuid.UUID] = Form(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    post = s.create_post(db, s.require_poster(db, user), files, caption, place, trip_id)
    analytics.track(db, user.id, "post_created", media=len(files))
    db.commit()
    return {"post": post}


@router.get("/feed")
def feed(cursor: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return s.feed(db, user.id, cursor)


@router.get("/explore")
def explore(cursor: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return s.explore(db, user.id, cursor)


@router.get("/posts/{post_id}")
def get_post(post_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"post": s.get_post(db, user.id, post_id)}


@router.delete("/posts/{post_id}")
def delete_post(post_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s.delete_post(db, user.id, post_id)
    return {"deleted": True}


@router.post("/posts/{post_id}/like")
def like(post_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s.require_profile(db, user.id)
    out = s.like(db, user.id, post_id, True)
    db.commit()
    return out


@router.delete("/posts/{post_id}/like")
def unlike(post_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    out = s.like(db, user.id, post_id, False)
    db.commit()
    return out


@router.get("/posts/{post_id}/comments")
def comments(post_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"comments": s.comments(db, user.id, post_id)}


@router.post("/posts/{post_id}/comments", status_code=201)
def add_comment(post_id: uuid.UUID, payload: CommentCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = s.add_comment(db, s.require_poster(db, user), post_id, payload.body)
    db.commit()
    return {"comment": c}


@router.delete("/comments/{comment_id}")
def delete_comment(comment_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s.delete_comment(db, user.id, comment_id)
    db.commit()
    return {"deleted": True}


@router.post("/reports", status_code=201)
def report(payload: ReportCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target_id = payload.target_id
    if payload.target_type == "user":
        target = s.by_username(db, payload.username or "")
        if target is None:
            raise s.NOT_FOUND
        target_id = target.user_id
    if target_id is None:
        raise HTTPException(status_code=422, detail="What are you reporting?")
    s.report(db, user.id, payload.target_type, target_id, payload.reason, payload.details)
    db.commit()
    return {"ok": True, "message": "Thanks for telling us. We'll review it."}


# --- travel buddies -------------------------------------------------------------------------------

@router.get("/discover")
def discover(place: str = Query(..., min_length=2, max_length=100), month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Who else is going to `place` (in `month`, e.g. 2026-12). Only trips their owners opted in."""
    from app.services import discover as d
    s.require_profile(db, user.id)
    people = d.search(db, user.id, place, month)
    analytics.track(db, user.id, "buddy_search", place=place.strip().title(), month=month, found=len(people))
    db.commit()
    return {"people": people}
