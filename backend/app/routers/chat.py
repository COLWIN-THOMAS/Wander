import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.models.user import User
from app.deps import get_owned_trip
from app.models.trip import Trip
from app.schemas.chat import ChatHistoryResponse, ChatRequest, ChatResponse, PrefetchRequest, QuickPlanRequest, TripSessionResponse
from app.services import conversation, planner, progress

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    location = (payload.lat, payload.lon) if payload.lat is not None and payload.lon is not None else None
    return conversation.handle_turn(db, user, payload.session_id, payload.message, location=location)


@router.post("/quick", response_model=ChatResponse)
def quick(payload: QuickPlanRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Plan a trip from the quick form in one step (no chat turns)."""
    return conversation.quick_plan(db, user, payload.session_id, payload.model_dump(exclude={"session_id"}))


@router.post("/prefetch", status_code=202)
def prefetch(payload: PrefetchRequest, user: User = Depends(get_current_user)):
    """Start finding places for a trip the traveller is still describing. Returns at once."""
    slots, _ = conversation.form_slots(payload.model_dump())
    planner.prefetch(slots)
    return {"started": True}


@router.post("/trip/{trip_id}", response_model=TripSessionResponse)
def session_for_trip(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The conversation attached to this trip (the one that planned it, or a fresh one already past planning)."""
    session = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id, ChatSession.trip_id == trip.id)
        .order_by(ChatSession.updated_at.desc())
        .first()
    )
    if session is None:
        session = ChatSession(id=uuid.uuid4(), user_id=user.id, state="POST_PLAN", trip_id=trip.id, fallback_count=0,
                              slots={"destination": trip.destination, "budget_total": float(trip.budget_total),
                                     "days_count": trip.days_count, "preferences": trip.preferences or [], "diet": trip.diet,
                                     "travellers": trip.travellers or 1})
        db.add(session)
        db.commit()
    return {"session_id": session.id}


@router.get("/{session_id}/progress")
def build_progress(session_id: uuid.UUID, user: User = Depends(get_current_user)):
    """While a plan is being built: what Ava is doing and the days written so far (polled by the plan page)."""
    return progress.get(conversation.progress_key(user.id, session_id)) or {"stage": "idle", "days": [], "highlights": [], "done": False}


@router.get("/{session_id}", response_model=ChatHistoryResponse)
def history(session_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    session = db.get(ChatSession, session_id)
    if session is None:  # a brand-new conversation: nothing stored yet
        return {"session_id": session_id, "state": "COLLECTING", "slots": {}, "next_field": "destination", "trip_id": None, "messages": []}
    if session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.seq)
        .all()
    )
    return {
        "session_id": session.id,
        "state": session.state,
        "slots": session.slots or {},
        "next_field": conversation.next_field(session),
        "trip_id": session.trip_id,
        "messages": messages,
    }
