"""What moderators see and do: the queue of reports, taking a post down, suspending an account.

Suspending ends every session (token_version), hides all of that person's posts and makes them
unfindable; their messages stay in other people's chats (they're part of those people's record) but
nobody can start a new conversation with them. Every action is recorded on the report it closes."""
import datetime
import uuid
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.dm import Message
from app.models.social import Comment, Post, PostMedia, Profile, Report
from app.models.user import User
from app.services.media_store import url_for


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _owner_of(db: Session, r: Report) -> Optional[uuid.UUID]:
    if r.target_type == "user":
        return r.target_id
    if r.target_type == "post":
        p = db.get(Post, r.target_id)
        return p.author_id if p else None
    if r.target_type == "comment":
        c = db.get(Comment, r.target_id)
        return c.author_id if c else None
    if r.target_type == "message":
        m = db.get(Message, r.target_id)
        return m.sender_id if m else None
    return None


def _preview(db: Session, r: Report) -> dict:
    if r.target_type == "post":
        p = db.get(Post, r.target_id)
        if p is None:
            return {"gone": True}
        first = db.query(PostMedia).filter(PostMedia.post_id == p.id).order_by(PostMedia.position).first()
        return {"caption": p.caption, "thumb_url": url_for(first.thumb_key) if first else None, "hidden": p.hidden_at is not None, "post_id": str(p.id)}
    if r.target_type == "comment":
        c = db.get(Comment, r.target_id)
        return {"text": c.body} if c else {"gone": True}
    if r.target_type == "message":
        m = db.get(Message, r.target_id)
        return {"text": m.body} if m else {"gone": True}
    return {}


def queue(db: Session, status: str = "open", limit: int = 50) -> List[dict]:
    rows = db.query(Report).filter(Report.status == status).order_by(Report.created_at.asc() if status == "open" else Report.created_at.desc()).limit(limit).all()
    out = []
    for r in rows:
        owner_id = _owner_of(db, r)
        owner = db.get(Profile, owner_id) if owner_id else None
        reporter = db.get(Profile, r.reporter_id)
        user = db.get(User, owner_id) if owner_id else None
        reports_against = db.query(Report).filter(Report.target_id == r.target_id).count()
        out.append({
            "id": r.id, "target_type": r.target_type, "target_id": r.target_id, "reason": r.reason, "details": r.details,
            "status": r.status, "action": r.action, "created_at": r.created_at,
            "reporter": reporter.username if reporter else None,
            "owner": None if owner is None else {"username": owner.username, "display_name": owner.display_name,
                                                 "suspended": bool(user and user.banned_at)},
            "times_reported": reports_against, "preview": _preview(db, r),
        })
    return out


def _close(db: Session, moderator: User, target_id, action: str) -> None:
    db.query(Report).filter(Report.target_id == target_id, Report.status == "open").update(
        {"status": "dismissed" if action == "dismissed" else "actioned", "resolved_at": _now(),
         "resolved_by": moderator.id, "action": action}, synchronize_session=False)


def resolve(db: Session, moderator: User, report_id, action: str, reason: Optional[str] = None) -> None:
    r = db.get(Report, report_id)
    if r is None:
        raise HTTPException(status_code=404, detail="No such report.")
    if action == "dismiss":
        _close(db, moderator, r.target_id, "dismissed")
    elif action == "hide":
        if r.target_type != "post":
            raise HTTPException(status_code=422, detail="Only posts can be hidden; suspend the account instead.")
        hide_post(db, moderator, r.target_id)
    elif action == "suspend":
        owner = _owner_of(db, r)
        if owner is None:
            raise HTTPException(status_code=404, detail="That account no longer exists.")
        suspend(db, moderator, owner, reason or "Breaking the community rules.")
        _close(db, moderator, r.target_id, "suspended")
    else:
        raise HTTPException(status_code=422, detail="Unknown action.")
    db.flush()


def hide_post(db: Session, moderator: User, post_id) -> None:
    p = db.get(Post, post_id)
    if p is None:
        raise HTTPException(status_code=404, detail="No such post.")
    p.hidden_at = p.hidden_at or _now()
    _close(db, moderator, post_id, "hid_post")


def unhide_post(db: Session, post_id) -> None:
    p = db.get(Post, post_id)
    if p is None:
        raise HTTPException(status_code=404, detail="No such post.")
    p.hidden_at = None


def suspend(db: Session, moderator: User, user_id, reason: str) -> None:
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status_code=404, detail="No such account.")
    if u.is_admin:
        raise HTTPException(status_code=409, detail="Moderators can't suspend another moderator here.")
    u.banned_at, u.ban_reason = _now(), (reason or "")[:300]
    u.token_version = (u.token_version or 0) + 1  # signed out everywhere, right now
    db.query(Post).filter(Post.author_id == u.id, Post.hidden_at.is_(None)).update({"hidden_at": _now()}, synchronize_session=False)
    _close(db, moderator, u.id, "suspended")


def unsuspend(db: Session, user_id) -> None:
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status_code=404, detail="No such account.")
    u.banned_at, u.ban_reason = None, None
