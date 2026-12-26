"""Notifications: created where things happen (likes, comments, follows, group invites), listed newest
first, and pushed live. The live push is sent only after the database commit, so a browser that
reacts to it always finds the new notification.

- Nobody is notified about their own actions, or by someone they've blocked (or who blocked them).
- Liking, unliking and liking again doesn't stack up: one notification per person, kind and post,
  moved to the top; unliking (or unfollowing) takes it away."""
import base64
import datetime
import uuid
from typing import Dict, List, Optional

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.models.social import Post, PostMedia, Profile
from app.services.media_store import url_for

STACKING = {"like", "follow", "follow_request", "follow_accepted"}


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _queue_push(db: Session, user_id) -> None:
    db.info.setdefault("notify_users", set()).add(str(user_id))


@event.listens_for(Session, "after_commit")
def _push_after_commit(session: Session) -> None:
    users = session.info.pop("notify_users", None)
    if users:
        from app.services.realtime import hub
        hub.publish(users, {"type": "notification"})


@event.listens_for(Session, "after_rollback")
def _drop_after_rollback(session: Session) -> None:
    session.info.pop("notify_users", None)


def notify(db: Session, user_id, actor_id, kind: str, post_id=None, conversation_id=None, text: Optional[str] = None) -> None:
    from app.services import social
    if user_id is None or actor_id is None or str(user_id) == str(actor_id):
        return
    if social.is_blocked_between(db, user_id, actor_id):
        return
    if kind in STACKING:
        _remove(db, user_id, actor_id, kind, post_id)
    db.add(Notification(id=uuid.uuid4(), user_id=user_id, actor_id=actor_id, kind=kind, post_id=post_id,
                        conversation_id=conversation_id, text=(text or None) and text.strip()[:200], created_at=_now()))
    db.flush()
    _queue_push(db, user_id)


def _remove(db: Session, user_id, actor_id, kind: str, post_id=None) -> int:
    q = db.query(Notification).filter(Notification.user_id == user_id, Notification.actor_id == actor_id, Notification.kind == kind)
    q = q.filter(Notification.post_id == post_id) if post_id else q.filter(Notification.post_id.is_(None))
    return q.delete(synchronize_session=False)


def retract(db: Session, user_id, actor_id, kind: str, post_id=None) -> None:
    if _remove(db, user_id, actor_id, kind, post_id):
        _queue_push(db, user_id)


def _cursor(n: Notification) -> str:
    return base64.urlsafe_b64encode("{}|{}".format(n.created_at.isoformat(), n.id).encode()).decode()


def listing(db: Session, me, cursor: Optional[str] = None, limit: int = 30) -> dict:
    from app.services import social
    q = db.query(Notification).filter(Notification.user_id == me)
    hidden = social._blocked_ids(db, me)
    if hidden:
        q = q.filter(Notification.actor_id.notin_(hidden))
    if cursor:
        try:
            at, nid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
            at_dt = datetime.datetime.fromisoformat(at)
            q = q.filter((Notification.created_at < at_dt) | ((Notification.created_at == at_dt) & (Notification.id < uuid.UUID(nid))))
        except (ValueError, TypeError):
            pass
    rows = q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit + 1).all()
    more, rows = len(rows) > limit, rows[:limit]
    actors: Dict = {p.user_id: p for p in db.query(Profile).filter(Profile.user_id.in_({r.actor_id for r in rows} or {None}))}
    thumbs: Dict = {}
    post_ids = {r.post_id for r in rows if r.post_id}
    if post_ids:
        visible = {p.id for p in db.query(Post).filter(Post.id.in_(post_ids), Post.hidden_at.is_(None))}
        for m in db.query(PostMedia).filter(PostMedia.post_id.in_(visible)).order_by(PostMedia.position.desc()):
            thumbs[m.post_id] = url_for(m.thumb_key)
    items = []
    for r in rows:
        actor = actors.get(r.actor_id)
        if actor is None:
            continue  # the person left Wander
        items.append({"id": r.id, "kind": r.kind, "actor": social.profile_card(actor), "post_id": r.post_id,
                      "thumb_url": thumbs.get(r.post_id), "conversation_id": r.conversation_id, "text": r.text,
                      "created_at": r.created_at, "read": r.read_at is not None})
    return {"notifications": items, "next_cursor": _cursor(rows[-1]) if more and rows else None}


def unread_count(db: Session, me) -> int:
    from app.services import social
    q = db.query(Notification).filter(Notification.user_id == me, Notification.read_at.is_(None))
    hidden = social._blocked_ids(db, me)
    if hidden:
        q = q.filter(Notification.actor_id.notin_(hidden))
    return q.count()


def mark_all_read(db: Session, me) -> None:
    db.query(Notification).filter(Notification.user_id == me, Notification.read_at.is_(None)).update(
        {"read_at": _now()}, synchronize_session=False)
