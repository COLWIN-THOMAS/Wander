"""Chat rules: who can message whom, message requests, groups, reading, unsending, inboxes.

- You need a traveller profile to chat (people message a @username, not an email).
- Blocked in either direction: no new conversation, no messages, can't be added to a group.
- A message from someone you don't follow lands in Requests (status "request"); replying or tapping
  Accept moves it to your inbox. Group invites from people you don't follow work the same way.
- Deleting a chat sets your membership to "left"; a new message brings it back (as a request again if
  you don't follow the sender).
- A trip group is a group chat tied to one trip. Its active members can open that trip's plan
  (read-only); only the trip's owner adds or removes people, since joining grants access to the plan.
- Every change is pushed live to the members' open sockets (services/realtime.py).
"""
import base64
import datetime
import uuid
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import and_, func, select, text, tuple_
from sqlalchemy.orm import Session

from app.models.dm import Conversation, ConversationMember, Message
from app.models.social import Follow, Post, PostMedia, Profile
from app.models.trip import Trip
from app.services import social
from app.services.media_store import url_for
from app.services.realtime import hub

MAX_BODY = 4000
MAX_GROUP = 32
LIMITS = {"messages_per_minute": 30, "messages_per_day": 1500, "new_chats_per_day": 60}
NO_CHAT = HTTPException(status_code=404, detail="This conversation isn't available.")


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _follows(db: Session, follower, followee) -> bool:
    return social.follow_status(db, follower, followee) == "accepted"


def _status_for(db: Session, recipient, sender) -> str:
    """A new chat (or invite) from someone the recipient follows goes straight to their inbox."""
    return "active" if _follows(db, recipient, sender) else "request"


def _membership(db: Session, conv_id, user_id, allow_left: bool = False) -> ConversationMember:
    m = db.get(ConversationMember, (conv_id, user_id))
    if m is None or (m.status == "left" and not allow_left):
        raise NO_CHAT
    return m


def _member_ids(db: Session, conv_id, include_left: bool = False) -> List[uuid.UUID]:
    q = db.query(ConversationMember.user_id).filter(ConversationMember.conversation_id == conv_id)
    if not include_left:
        q = q.filter(ConversationMember.status != "left")
    return [r[0] for r in q]


def _check_rate(db: Session, me) -> None:
    minute = db.query(func.count(Message.id)).filter(Message.sender_id == me, Message.created_at > now() - datetime.timedelta(minutes=1)).scalar()
    if minute >= LIMITS["messages_per_minute"]:
        raise HTTPException(status_code=429, detail="You're sending messages very fast. Take a breath and try again.")
    day = db.query(func.count(Message.id)).filter(Message.sender_id == me, Message.created_at > now() - datetime.timedelta(days=1)).scalar()
    if day >= LIMITS["messages_per_day"]:
        raise HTTPException(status_code=429, detail="You've reached today's message limit.")


def _check_new_chats(db: Session, me) -> None:
    n = db.query(func.count(Conversation.id)).filter(Conversation.created_by == me, Conversation.created_at > now() - datetime.timedelta(days=1)).scalar()
    if n >= LIMITS["new_chats_per_day"]:
        raise HTTPException(status_code=429, detail="You've started a lot of new chats today. Try again tomorrow.")


# ------------------------------------------------------------------ starting conversations

def start_direct(db: Session, me: Profile, username: str) -> Conversation:
    other = social.by_username(db, username)
    if other is None or other.user_id == me.user_id or social.is_blocked_between(db, me.user_id, other.user_id):
        raise social.NOT_FOUND
    a, b = sorted([str(me.user_id), str(other.user_id)])
    conv = db.query(Conversation).filter(Conversation.direct_key == "{}:{}".format(a, b)).first()
    if conv is not None:
        mine = db.get(ConversationMember, (conv.id, me.user_id))
        if mine and mine.status == "left":
            mine.status = "active"  # reopening a chat you deleted
        db.flush()
        return conv
    _check_new_chats(db, me.user_id)
    conv = Conversation(id=uuid.uuid4(), kind="direct", direct_key="{}:{}".format(a, b), created_by=me.user_id, created_at=now(), last_message_at=now())
    db.add(conv)
    db.flush()
    t = now()  # every timestamp comes from the app's clock, never mixed with the database's
    db.add(ConversationMember(conversation_id=conv.id, user_id=me.user_id, role="member", status="active", joined_at=t, last_read_at=t))
    # nothing is shown to them until the first message arrives; their status is decided then
    db.add(ConversationMember(conversation_id=conv.id, user_id=other.user_id, role="member", status="left", joined_at=t))
    db.flush()
    return conv


def _invite(db: Session, conv: Conversation, inviter, usernames: List[str]) -> List[uuid.UUID]:
    added = []
    for u in {social.normalize_username(x) for x in usernames if x}:
        p = social.by_username(db, u)
        if p is None or p.user_id == inviter or social.is_blocked_between(db, inviter, p.user_id):
            continue
        existing = db.get(ConversationMember, (conv.id, p.user_id))
        if existing and existing.status != "left":
            continue
        count = db.query(func.count()).select_from(ConversationMember).filter(
            ConversationMember.conversation_id == conv.id, ConversationMember.status != "left").scalar()
        if count >= MAX_GROUP:
            raise HTTPException(status_code=422, detail="Groups can have up to {} people.".format(MAX_GROUP))
        status = _status_for(db, p.user_id, inviter)
        if existing:
            existing.status, existing.joined_at = status, now()
        else:
            db.add(ConversationMember(conversation_id=conv.id, user_id=p.user_id, role="member", status=status, joined_at=now()))
        added.append(p.user_id)
    db.flush()
    from app.services import notifications
    for uid in added:
        notifications.notify(db, uid, inviter, "trip_invite" if conv.trip_id else "group_invite",
                             conversation_id=conv.id, text=conv.title)
    return added


def create_group(db: Session, me: Profile, usernames: List[str], title: Optional[str]) -> Conversation:
    if not usernames:
        raise HTTPException(status_code=422, detail="Add at least one person.")
    _check_new_chats(db, me.user_id)
    conv = Conversation(id=uuid.uuid4(), kind="group", title=(title or "").strip()[:60] or None, created_by=me.user_id, created_at=now(), last_message_at=now())
    db.add(conv)
    db.flush()
    t = now()
    db.add(ConversationMember(conversation_id=conv.id, user_id=me.user_id, role="owner", status="active", joined_at=t, last_read_at=t))
    db.flush()
    if not _invite(db, conv, me.user_id, usernames):
        raise HTTPException(status_code=422, detail="None of those people can be added.")
    return conv


def add_members(db: Session, me, conv_id, usernames: List[str]) -> None:
    conv = db.get(Conversation, conv_id)
    mine = _membership(db, conv_id, me)
    if conv is None or conv.kind != "group" or mine.status != "active":
        raise NO_CHAT
    if conv.trip_id and not _owns_trip(db, me, conv.trip_id):
        raise HTTPException(status_code=403, detail="Only the trip's planner can add people, since they'll see the plan.")
    added = _invite(db, conv, me, usernames)
    hub.publish(_member_ids(db, conv_id), {"type": "conversation", "conversation_id": conv_id})
    return added


def rename(db: Session, me, conv_id, title: str) -> None:
    conv = db.get(Conversation, conv_id)
    if conv is None or conv.kind != "group" or _membership(db, conv_id, me).status != "active":
        raise NO_CHAT
    conv.title = (title or "").strip()[:60] or None
    db.flush()
    hub.publish(_member_ids(db, conv_id), {"type": "conversation", "conversation_id": conv_id})


def _owns_trip(db: Session, me, trip_id) -> bool:
    return db.query(Trip.id).filter(Trip.id == trip_id, Trip.user_id == me).first() is not None


def trip_group_id(db: Session, trip_id) -> Optional[uuid.UUID]:
    row = db.query(Conversation.id).filter(Conversation.trip_id == trip_id).first()
    return row[0] if row else None


def trip_group_summary(db: Session, trip_id, me) -> Optional[dict]:
    cid = trip_group_id(db, trip_id)
    if cid is None:
        return None
    rows = _member_cards(db, [cid]).get(cid, [])
    return {
        "id": cid,
        "in_chat": any(m.user_id == me and m.status == "active" for m, _ in rows),
        "members": [{**social.profile_card(p), "status": m.status} for m, p in rows if m.user_id != me and m.status != "left"],
    }


def open_trip_group(db: Session, me: Profile, trip: Trip, usernames: List[str]) -> Conversation:
    """The trip's group chat: made on first use, then people are added to it. The planner (re)joins it
    as owner even if they'd left the chat earlier."""
    conv = db.query(Conversation).filter(Conversation.trip_id == trip.id).with_for_update().first()
    if conv is None:
        if not usernames:
            raise HTTPException(status_code=422, detail="Add at least one person.")
        _check_new_chats(db, me.user_id)
        title = "{} trip".format(trip.destination)[:60]
        conv = Conversation(id=uuid.uuid4(), kind="group", title=title, trip_id=trip.id, created_by=me.user_id, created_at=now(), last_message_at=now())
        db.add(conv)
        db.flush()
    t = now()
    mine = db.get(ConversationMember, (conv.id, me.user_id))
    if mine is None:
        db.add(ConversationMember(conversation_id=conv.id, user_id=me.user_id, role="owner", status="active", joined_at=t, last_read_at=t))
    elif mine.status != "active" or mine.role != "owner":
        if mine.status == "left":
            mine.joined_at = t
        mine.status, mine.role, mine.last_read_at = "active", "owner", t
    db.flush()
    if usernames and not _invite(db, conv, me.user_id, usernames) and len(_member_ids(db, conv.id)) < 2:
        raise HTTPException(status_code=422, detail="None of those people can be added.")
    hub.publish(_member_ids(db, conv.id), {"type": "conversation", "conversation_id": conv.id})
    return conv


def remove_member(db: Session, me, conv_id, username: str) -> None:
    """The group's owner takes someone out (for a trip group, they also lose the plan)."""
    conv = db.get(Conversation, conv_id)
    mine = _membership(db, conv_id, me)
    if conv is None or conv.kind != "group" or mine.status != "active" or mine.role != "owner":
        raise HTTPException(status_code=403, detail="Only the group's owner can remove people.")
    p = social.by_username(db, social.normalize_username(username))
    them = db.get(ConversationMember, (conv_id, p.user_id)) if p else None
    if them is None or them.status == "left" or them.user_id == me:
        raise HTTPException(status_code=404, detail="That person isn't in this group.")
    notify = _member_ids(db, conv_id)
    them.status = "left"
    db.flush()
    db.commit()
    hub.publish(notify, {"type": "conversation", "conversation_id": conv_id})


def group_trip(db: Session, me, conv_id) -> Trip:
    """The trip behind a trip group, for someone allowed to see it: an active member (an invite still
    in Requests doesn't count until it's accepted)."""
    conv = db.get(Conversation, conv_id)
    mine = _membership(db, conv_id, me)
    trip = db.get(Trip, conv.trip_id) if conv and conv.trip_id else None
    if trip is None or mine.status != "active":
        raise HTTPException(status_code=404, detail="This trip plan isn't available.")
    return trip


# ------------------------------------------------------------------ messages

def _cursor(created_at, mid) -> str:
    return base64.urlsafe_b64encode("{}|{}".format(created_at.isoformat(), mid).encode()).decode()


def _uncursor(c: Optional[str]):
    if not c:
        return None
    try:
        ts, mid = base64.urlsafe_b64decode(c.encode()).decode().split("|")
        return datetime.datetime.fromisoformat(ts), uuid.UUID(mid)
    except Exception:
        raise HTTPException(status_code=422, detail="Bad cursor")


def _serialize(db: Session, me, msgs: List[Message]) -> List[dict]:
    if not msgs:
        return []
    senders = {p.user_id: p for p in db.query(Profile).filter(Profile.user_id.in_({m.sender_id for m in msgs}))}
    post_ids = {m.post_id for m in msgs if m.post_id and not m.unsent_at}
    posts: Dict[uuid.UUID, dict] = {}
    if post_ids:
        for p in db.query(Post).filter(Post.id.in_(post_ids), Post.status == "ready", Post.hidden_at.is_(None)):
            author = db.get(Profile, p.author_id)
            if author is None or not social.can_view_posts(db, me, author):
                continue  # a shared post from a private/blocked account shows as unavailable
            first = db.query(PostMedia).filter(PostMedia.post_id == p.id).order_by(PostMedia.position).first()
            posts[p.id] = {"id": p.id, "author": social.profile_card(author), "caption": (p.caption or "")[:140],
                           "thumb_url": url_for(first.thumb_key) if first else None}
    out = []
    for m in msgs:
        s = senders.get(m.sender_id)
        out.append({
            "id": m.id, "conversation_id": m.conversation_id, "created_at": m.created_at, "is_mine": m.sender_id == me,
            "sender": social.profile_card(s) if s else None,
            "unsent": m.unsent_at is not None,
            "body": None if m.unsent_at else m.body,
            "post": None if m.unsent_at or not m.post_id else posts.get(m.post_id, {"unavailable": True}),
        })
    return out


def send(db: Session, me: Profile, conv_id, body: Optional[str], post_id: Optional[uuid.UUID] = None) -> dict:
    conv = db.get(Conversation, conv_id)
    if conv is None:
        raise NO_CHAT
    mine = _membership(db, conv_id, me.user_id)
    body = (body or "").strip()
    if not body and not post_id:
        raise HTTPException(status_code=422, detail="Write a message first.")
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=422, detail="Messages can be up to {} characters.".format(MAX_BODY))
    if post_id:
        social.visible_post(db, me.user_id, post_id)  # you can only share what you can see
    members = db.query(ConversationMember).filter(ConversationMember.conversation_id == conv_id).all()
    if conv.kind == "direct":
        other = next(m for m in members if m.user_id != me.user_id)
        if social.is_blocked_between(db, me.user_id, other.user_id):
            raise HTTPException(status_code=403, detail="You can't message this person.")
    _check_rate(db, me.user_id)
    if mine.status == "request":
        mine.status = "active"  # replying accepts the request
    t = now()
    msg = Message(id=uuid.uuid4(), conversation_id=conv_id, sender_id=me.user_id, body=body or None, post_id=post_id, created_at=t)
    db.add(msg)
    conv.last_message_at = t
    mine.last_read_at = t
    for m in members:
        if m.user_id != me.user_id and m.status == "left" and conv.kind == "direct":
            m.status = _status_for(db, m.user_id, me.user_id)  # a deleted chat comes back with the new message
    db.flush()
    out = _serialize(db, me.user_id, [msg])[0]
    recipients = [m.user_id for m in members if m.status != "left"]
    db.commit()
    for uid in recipients:
        hub.publish([uid], {"type": "message", "message": {**out, "is_mine": uid == me.user_id}})
    return out


def messages(db: Session, me, conv_id, before: Optional[str], limit: int = 40) -> dict:
    mine = _membership(db, conv_id, me)
    q = db.query(Message).filter(Message.conversation_id == conv_id)
    if mine.status == "request" or db.get(Conversation, conv_id).kind == "group":
        q = q.filter(Message.created_at >= mine.joined_at)  # no history from before you joined (same clock, so exact)
    c = _uncursor(before)
    if c:
        q = q.filter(tuple_(Message.created_at, Message.id) < tuple_(c[0], c[1]))
    rows = q.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit + 1).all()
    more = len(rows) > limit
    rows = rows[:limit]
    return {"messages": _serialize(db, me, rows), "next_cursor": _cursor(rows[-1].created_at, rows[-1].id) if more else None}


def mark_read(db: Session, me, conv_id) -> None:
    mine = _membership(db, conv_id, me)
    mine.last_read_at = now()
    db.flush()
    db.commit()
    others = [u for u in _member_ids(db, conv_id) if u != me]
    hub.publish(others, {"type": "read", "conversation_id": conv_id, "user_id": me, "at": mine.last_read_at})


def unsend(db: Session, me, message_id) -> None:
    m = db.get(Message, message_id)
    if m is None or m.sender_id != me or m.unsent_at:
        raise HTTPException(status_code=404, detail="Message not found.")
    m.unsent_at, m.body, m.post_id = now(), None, None
    db.flush()
    db.commit()
    hub.publish(_member_ids(db, m.conversation_id), {"type": "unsent", "conversation_id": m.conversation_id, "message_id": m.id})


def answer_request(db: Session, me, conv_id, accept: bool) -> None:
    mine = _membership(db, conv_id, me)
    if mine.status != "request":
        return
    mine.status = "active" if accept else "left"
    if accept:
        mine.last_read_at = now()
    db.flush()


def leave(db: Session, me, conv_id) -> None:
    mine = _membership(db, conv_id, me)
    mine.status = "left"
    db.flush()
    db.commit()
    hub.publish(_member_ids(db, conv_id), {"type": "conversation", "conversation_id": conv_id})


# ------------------------------------------------------------------ inbox

def _member_cards(db: Session, conv_ids) -> Dict[uuid.UUID, list]:
    rows = (db.query(ConversationMember, Profile).join(Profile, Profile.user_id == ConversationMember.user_id)
            .filter(ConversationMember.conversation_id.in_(conv_ids)).all())
    out: Dict[uuid.UUID, list] = {}
    for m, p in rows:
        out.setdefault(m.conversation_id, []).append((m, p))
    return out


def _title(conv: Conversation, others: List[Profile]) -> str:
    if conv.title:
        return conv.title
    names = [p.display_name for p in others]
    if not names:
        return "Just you"
    return names[0] if conv.kind == "direct" else ", ".join(names[:3]) + (" +{}".format(len(names) - 3) if len(names) > 3 else "")


def inbox(db: Session, me, box: str = "active") -> List[dict]:
    mine = {m.conversation_id: m for m in db.query(ConversationMember).filter(ConversationMember.user_id == me, ConversationMember.status == box)}
    if not mine:
        return []
    ids = list(mine)
    convs = {c.id: c for c in db.query(Conversation).filter(Conversation.id.in_(ids))}
    members = _member_cards(db, ids)
    # the latest message of each conversation, in one query
    last = {r.conversation_id: r for r in db.execute(text(
        "SELECT DISTINCT ON (conversation_id) conversation_id, sender_id, body, post_id, unsent_at, created_at "
        "FROM messages WHERE conversation_id = ANY(:ids) ORDER BY conversation_id, created_at DESC"), {"ids": ids})}
    unread = dict(db.execute(select(Message.conversation_id, func.count()).join(
        ConversationMember, and_(ConversationMember.conversation_id == Message.conversation_id, ConversationMember.user_id == me))
        .where(Message.conversation_id.in_(ids), Message.sender_id != me, Message.unsent_at.is_(None),
               (ConversationMember.last_read_at.is_(None)) | (Message.created_at > ConversationMember.last_read_at))
        .group_by(Message.conversation_id)).all())
    hidden = social._blocked_ids(db, me)
    out = []
    for cid, conv in convs.items():
        others = [p for m, p in members.get(cid, []) if m.user_id != me and m.status != "left"]
        if conv.kind == "direct":
            others = [p for m, p in members.get(cid, []) if m.user_id != me]
            if any(p.user_id in hidden for p in others):
                continue
        lm = last.get(cid)
        if lm is None and box == "active" and conv.kind == "direct":
            continue  # an empty direct chat (started, nothing sent yet) stays out of the inbox
        preview = None
        if lm:
            who = "You: " if lm.sender_id == me else ""
            preview = who + ("Message unsent" if lm.unsent_at else "Shared a post" if lm.post_id and not lm.body else (lm.body or "")[:120])
        out.append({
            "id": cid, "kind": conv.kind, "title": _title(conv, others),
            "members": [social.profile_card(p) for p in others],
            "last_message": preview, "last_message_at": lm.created_at if lm else conv.last_message_at,
            "unread": unread.get(cid, 0), "status": mine[cid].status, "is_trip": conv.trip_id is not None,
        })
    out.sort(key=lambda c: c["last_message_at"], reverse=True)
    return out


def conversation(db: Session, me, conv_id) -> dict:
    mine = _membership(db, conv_id, me)
    conv = db.get(Conversation, conv_id)
    rows = _member_cards(db, [conv_id]).get(conv_id, [])
    others = [(m, p) for m, p in rows if m.user_id != me and (m.status != "left" or conv.kind == "direct")]
    return {
        "id": conv.id, "kind": conv.kind, "title": _title(conv, [p for _, p in others]), "custom_title": conv.title,
        "status": mine.status, "is_owner": mine.role == "owner",
        "members": [{**social.profile_card(p), "status": m.status, "last_read_at": m.last_read_at,
                     "online": hub.online(m.user_id)} for m, p in others],
        "blocked": conv.kind == "direct" and any(social.is_blocked_between(db, me, p.user_id) for _, p in others),
        "trip": _trip_card(db, conv, me) if mine.status == "active" else None,
    }


def _trip_card(db: Session, conv: Conversation, me) -> Optional[dict]:
    trip = db.get(Trip, conv.trip_id) if conv.trip_id else None
    if trip is None:
        return None
    return {"destination": trip.destination, "days_count": trip.days_count, "start_date": trip.start_date,
            "is_planner": trip.user_id == me, "trip_id": trip.id if trip.user_id == me else None}


def unread_summary(db: Session, me) -> dict:
    convs = inbox(db, me, "active")
    # same rules as the Requests tab (has a message, sender not blocked), so the badge always matches it
    return {"unread_chats": sum(1 for c in convs if c["unread"]), "requests": len(inbox(db, me, "request"))}


def member_ids_for_typing(db: Session, me, conv_id) -> List[uuid.UUID]:
    _membership(db, conv_id, me)
    return [u for u in _member_ids(db, conv_id) if u != me]
