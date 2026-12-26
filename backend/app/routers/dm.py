"""Direct messages API (/dm/*) and the live socket (/dm/ws). Rules live in services/dm.py."""
import asyncio
import uuid
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.deps import get_current_user
from app.models.user import User
from app import config
from app.deps import user_for_token
from app.services import dm, social, trip_view
from app.services.realtime import hub

router = APIRouter(prefix="/dm", tags=["messages"])


class StartDirect(BaseModel):
    username: str = Field(min_length=1, max_length=31)


class CreateGroup(BaseModel):
    usernames: List[str] = Field(min_length=1, max_length=dm.MAX_GROUP)
    title: Optional[str] = Field(default=None, max_length=60)


class SendMessage(BaseModel):
    body: Optional[str] = Field(default=None, max_length=dm.MAX_BODY)
    post_id: Optional[uuid.UUID] = None


class AddMembers(BaseModel):
    usernames: List[str] = Field(min_length=1, max_length=dm.MAX_GROUP)


class Rename(BaseModel):
    title: str = Field(max_length=60)


@router.get("/conversations")
def inbox(box: Literal["active", "request"] = "active", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"conversations": dm.inbox(db, user.id, box)}


@router.get("/unread")
def unread(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return dm.unread_summary(db, user.id)


@router.post("/conversations/direct")
def start_direct(payload: StartDirect, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = dm.start_direct(db, social.require_poster(db, user), payload.username)
    db.commit()
    return {"conversation": dm.conversation(db, user.id, conv.id)}


@router.post("/conversations/group", status_code=201)
def create_group(payload: CreateGroup, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = dm.create_group(db, social.require_poster(db, user), payload.usernames, payload.title)
    db.commit()
    return {"conversation": dm.conversation(db, user.id, conv.id)}


@router.get("/conversations/{conv_id}")
def conversation(conv_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"conversation": dm.conversation(db, user.id, conv_id)}


@router.get("/conversations/{conv_id}/messages")
def messages(conv_id: uuid.UUID, before: Optional[str] = Query(None, max_length=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return dm.messages(db, user.id, conv_id, before)


@router.post("/conversations/{conv_id}/messages", status_code=201)
def send(conv_id: uuid.UUID, payload: SendMessage, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    message = dm.send(db, social.require_poster(db, user), conv_id, payload.body, payload.post_id)
    from app.services import analytics
    analytics.track(db, user.id, "message_sent", shared_post=bool(payload.post_id))
    db.commit()
    return {"message": message}


@router.post("/conversations/{conv_id}/read")
def read(conv_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dm.mark_read(db, user.id, conv_id)
    return {"ok": True}


@router.post("/conversations/{conv_id}/accept")
def accept(conv_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dm.answer_request(db, user.id, conv_id, True)
    db.commit()
    return {"conversation": dm.conversation(db, user.id, conv_id)}


@router.post("/conversations/{conv_id}/decline")
def decline(conv_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dm.answer_request(db, user.id, conv_id, False)
    db.commit()
    return {"ok": True}


@router.post("/conversations/{conv_id}/members")
def add_members(conv_id: uuid.UUID, payload: AddMembers, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dm.add_members(db, user.id, conv_id, payload.usernames)
    db.commit()
    return {"conversation": dm.conversation(db, user.id, conv_id)}


@router.patch("/conversations/{conv_id}")
def rename(conv_id: uuid.UUID, payload: Rename, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dm.rename(db, user.id, conv_id, payload.title)
    db.commit()
    return {"conversation": dm.conversation(db, user.id, conv_id)}


@router.delete("/conversations/{conv_id}")
def leave(conv_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dm.leave(db, user.id, conv_id)
    return {"ok": True}


@router.delete("/conversations/{conv_id}/members/{username}")
def remove_member(conv_id: uuid.UUID, username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dm.remove_member(db, user.id, conv_id, username)
    return {"conversation": dm.conversation(db, user.id, conv_id)}


@router.get("/conversations/{conv_id}/trip")
def group_trip(conv_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The trip plan behind a trip group, for its members."""
    trip = dm.group_trip(db, user.id, conv_id)
    return {"trip": trip_view.plan_view(db, trip, for_group=True), "conversation": dm.conversation(db, user.id, conv_id)}


@router.delete("/messages/{message_id}")
def unsend(message_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dm.unsend(db, user.id, message_id)
    return {"ok": True}


@router.websocket("/ws")
async def socket(ws: WebSocket):
    """Live chat events. The website is signed in by its session cookie (and must come from one of our
    own origins); apps send {"type": "auth", "token": ...} as the first frame instead. After that the
    client sends typing and pings, and the server pushes message / read / unsent / typing / conversation events."""
    origin = ws.headers.get("origin")
    if origin and origin.rstrip("/") not in {o.rstrip("/") for o in config.CORS_ORIGINS}:
        await ws.close(code=4403)  # another website trying to use a visitor's cookie
        return
    await ws.accept()
    user_id = await asyncio.to_thread(_user_for, ws.cookies.get(config.COOKIE_NAME))
    if user_id is None:
        try:
            first = await asyncio.wait_for(ws.receive_json(), timeout=10)
        except (asyncio.TimeoutError, WebSocketDisconnect, RuntimeError, ValueError):
            await _close(ws)
            return
        token = str(first.get("token") or "") if isinstance(first, dict) and first.get("type") == "auth" else ""
        user_id = await asyncio.to_thread(_user_for, token)
    if user_id is None:
        await _close(ws)
        return
    hub.add(user_id, ws)
    try:
        await ws.send_json({"type": "ready"})
        while True:
            data = await ws.receive_json()
            if not isinstance(data, dict):
                continue
            if data.get("type") == "typing" and data.get("conversation_id"):
                try:
                    cid = uuid.UUID(str(data["conversation_id"]))
                except ValueError:
                    continue
                others = await asyncio.to_thread(_typing_targets, user_id, cid)
                if others:
                    hub.publish(others, {"type": "typing", "conversation_id": cid, "user_id": user_id})
            elif data.get("type") == "ping":
                hub.touch(user_id)  # still here: keeps the "online" dot on across servers
                await ws.send_json({"type": "pong"})
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        hub.remove(user_id, ws)


def _user_for(token):
    """The signed-in, not-suspended account for a login token (cookie or first frame)."""
    if not token:
        return None
    db = SessionLocal()
    try:
        user = user_for_token(db, token)
        return user.id if user is not None and user.banned_at is None else None
    finally:
        db.close()


async def _close(ws: WebSocket):
    try:
        await ws.close(code=4401)  # not signed in
    except RuntimeError:
        pass


def _typing_targets(user_id, conv_id):
    db = SessionLocal()
    try:
        return dm.member_ids_for_typing(db, user_id, conv_id)
    except Exception:
        return []
    finally:
        db.close()
