"""Your data, yours to take: one JSON file with everything Wander holds about an account (India's DPDP
Act gives people the right to a summary of their personal data; this goes further and hands it over).

Other people's content is left out except where it's part of your own record (a chat's other members are
named by @username only; their messages aren't included)."""
import datetime
from typing import Any, Dict

from sqlalchemy.orm import Session

from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.models.dm import Conversation, ConversationMember, Message
from app.models.expense import Expense
from app.models.social import Block, Comment, Follow, Post, PostLike, PostMedia, Profile
from app.models.trip import Trip
from app.models.user import User
from app.services.itinerary_view import load_days
from app.services.media_store import url_for


def _iso(v):
    return v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else v


def _usernames(db: Session, ids) -> Dict[Any, str]:
    ids = list(ids)
    if not ids:
        return {}
    return {p.user_id: p.username for p in db.query(Profile).filter(Profile.user_id.in_(ids))}


def export(db: Session, user: User) -> dict:
    trips = db.query(Trip).filter(Trip.user_id == user.id).order_by(Trip.created_at).all()
    profile = db.get(Profile, user.id)
    follows_out = [f.followee_id for f in db.query(Follow).filter(Follow.follower_id == user.id)]
    follows_in = [f.follower_id for f in db.query(Follow).filter(Follow.followee_id == user.id)]
    blocked = [b.blocked_id for b in db.query(Block).filter(Block.blocker_id == user.id)]
    names = _usernames(db, set(follows_out) | set(follows_in) | set(blocked))
    posts = db.query(Post).filter(Post.author_id == user.id).order_by(Post.created_at).all()
    media = {}
    for m in db.query(PostMedia).filter(PostMedia.post_id.in_([p.id for p in posts] or [None])):
        media.setdefault(m.post_id, []).append({"kind": m.kind, "url": url_for(m.key) if m.key else None})
    memberships = db.query(ConversationMember).filter(ConversationMember.user_id == user.id).all()
    conv_ids = [m.conversation_id for m in memberships]
    convs = {c.id: c for c in db.query(Conversation).filter(Conversation.id.in_(conv_ids or [None]))}
    members = {}
    for m in db.query(ConversationMember).filter(ConversationMember.conversation_id.in_(conv_ids or [None])):
        members.setdefault(m.conversation_id, []).append(m.user_id)
    member_names = _usernames(db, {u for us in members.values() for u in us})
    sent = db.query(Message).filter(Message.sender_id == user.id).order_by(Message.created_at).all()
    sessions = db.query(ChatSession).filter(ChatSession.user_id == user.id).all()
    chat = db.query(ChatMessage).filter(ChatMessage.session_id.in_([s.id for s in sessions] or [None])).order_by(ChatMessage.seq).all()

    return {
        "exported_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "account": {"email": user.email, "name": user.name, "created_at": _iso(user.created_at),
                    "email_confirmed_at": _iso(user.email_verified_at), "terms_accepted_at": _iso(user.terms_accepted_at)},
        "profile": None if profile is None else {
            "username": profile.username, "display_name": profile.display_name, "bio": profile.bio,
            "avatar_url": url_for(profile.avatar_key) if profile.avatar_key else None, "created_at": _iso(profile.created_at)},
        "trips": [{
            "destination": t.destination, "budget_total": float(t.budget_total), "days_count": t.days_count,
            "start_date": _iso(t.start_date), "travellers": t.travellers, "preferences": t.preferences, "diet": t.diet,
            "created_at": _iso(t.created_at),
            "days": [{"day_number": d["day_number"], "date": _iso(d["date"]), "city": d["city"],
                      "stops": [{"place": i["place_name"], "category": i["category"], "time": i["time_slot"],
                                 "estimated_cost": i["estimated_cost"], "visited": i["visited"]} for i in d["items"]]}
                     for d in load_days(db, t.id)],
            "expenses": [{"amount": float(e.amount), "category": e.category, "paid_by": e.paid_by, "logged_at": _iso(e.logged_at)}
                         for e in db.query(Expense).filter(Expense.trip_id == t.id).order_by(Expense.logged_at)],
        } for t in trips],
        "planning_chats": [{"role": m.role, "text": m.content, "at": _iso(m.created_at)} for m in chat],
        "posts": [{"caption": p.caption, "place": p.place, "created_at": _iso(p.created_at), "media": media.get(p.id, [])} for p in posts],
        "comments": [{"text": c.body, "on_post": str(c.post_id), "at": _iso(c.created_at)}
                     for c in db.query(Comment).filter(Comment.author_id == user.id).order_by(Comment.created_at)],
        "likes": [{"post": str(l.post_id), "at": _iso(l.created_at)} for l in db.query(PostLike).filter(PostLike.user_id == user.id)],
        "following": [names.get(i) for i in follows_out if names.get(i)],
        "followers": [names.get(i) for i in follows_in if names.get(i)],
        "blocked": [names.get(i) for i in blocked if names.get(i)],
        "conversations": [{
            "id": str(cid), "kind": convs[cid].kind if cid in convs else None,
            "title": convs[cid].title if cid in convs else None,
            "members": [member_names.get(u) for u in members.get(cid, []) if u != user.id and member_names.get(u)],
        } for cid in conv_ids],
        "messages_you_sent": [{"conversation": str(m.conversation_id), "text": None if m.unsent_at else m.body,
                               "shared_post": str(m.post_id) if m.post_id else None, "at": _iso(m.created_at)} for m in sent],
    }
