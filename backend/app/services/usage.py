"""Keeps the paid AI affordable.

1. Every Claude call is metered from its real token usage (`record`, called by llm.call_api).
2. An overall daily spending cap (AI_DAILY_BUDGET_USD) pauses every AI feature once it's reached -
   checked in llm.call_api itself, so no path can get around it.
3. Each person has daily limits per kind of paid action (`allow`): plans, edits, questions to Ava,
   extras (story, tips). Planning-chat messages keep their own daily count (MAX_MESSAGES_PER_DAY).

Who's asking travels in a context variable set by the route (`acting_as`); a call made on a background
thread still counts toward the overall cap, just without a person attached.
"""
import contextvars
import datetime
import logging
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import config

log = logging.getLogger(__name__)

# $ per million tokens (input, output) - Anthropic first-party prices. Unknown models are priced as the
# most expensive one we use, so the cap errs on the safe side.
PRICES = {
    "claude-haiku-4-5": (1.0, 5.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-opus-5-5": (4.0, 20.0),
}
FALLBACK_PRICE = (4.0, 20.0)
CACHE_WRITE, CACHE_READ = 1.25, 0.10

LIMITS = {  # paid actions per person per 24 hours
    "plan": config.AI_LIMIT_PLANS,
    "edit": config.AI_LIMIT_EDITS,
    "ask": config.AI_LIMIT_ASK,
    "extra": config.AI_LIMIT_EXTRAS,
}
MESSAGES = {
    "plan": "You've built {n} plans today - that's the daily limit. You can still edit your trips; new plans open up tomorrow.",
    "edit": "You've made {n} AI changes today - that's the daily limit. Manual changes still work; AI swaps open up tomorrow.",
    "ask": "You've asked Ava {n} questions today - that's the daily limit. She's back tomorrow.",
    "extra": "That's {n} stories and tips today - the daily limit. More tomorrow.",
}
PAUSED = "Ava is taking a short break - today's AI capacity is used up. Everything else works, and she's back tomorrow."

_actor: contextvars.ContextVar = contextvars.ContextVar("ai_actor", default=(None, None))
_spend_cache = {"at": 0.0, "usd": 0.0}
_lock = threading.Lock()


def cost_of(model: str, usage) -> float:
    if usage is None:
        return 0.0
    price_in, price_out = PRICES.get(model or "", FALLBACK_PRICE)
    get = lambda name: int(getattr(usage, name, 0) or 0)  # noqa: E731
    tokens_in = get("input_tokens") + get("cache_creation_input_tokens") * CACHE_WRITE + get("cache_read_input_tokens") * CACHE_READ
    return (tokens_in * price_in + get("output_tokens") * price_out) / 1_000_000


@contextmanager
def acting_as(user_id: Optional[uuid.UUID], kind: Optional[str]):
    token = _actor.set((user_id, kind))
    try:
        yield
    finally:
        _actor.reset(token)


def _session() -> Session:
    from app.database import SessionLocal
    return SessionLocal()


def _persist(row) -> None:
    """Its own short session, so a failed request can't lose the record of money already spent."""
    db = _session()
    try:
        db.add(row)
        db.commit()
    except Exception as e:  # metering must never break the feature it measures
        log.warning("could not record AI usage: %s", e)
        db.rollback()
    finally:
        db.close()


def record(model: str, usage) -> None:
    from app.models.usage import AiUsage
    cost = cost_of(model, usage)
    user_id, kind = _actor.get()
    with _lock:
        _spend_cache["usd"] += cost  # keep the cap current between refreshes
    _persist(AiUsage(id=uuid.uuid4(), user_id=user_id, kind=kind, model=model or "unknown",
                     input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
                     output_tokens=int(getattr(usage, "output_tokens", 0) or 0), cost_usd=round(cost, 6)))


def spent_today() -> float:
    """Dollars spent in the last 24 hours (re-read from the database at most every 30 seconds)."""
    now = time.time()
    with _lock:
        if now - _spend_cache["at"] < 30:
            return _spend_cache["usd"]
    from app.models.usage import AiUsage
    db = _session()
    try:
        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=24)
        usd = float(db.query(func.coalesce(func.sum(AiUsage.cost_usd), 0)).filter(AiUsage.created_at > since).scalar() or 0)
    except Exception as e:
        log.warning("could not read AI spend: %s", e)
        usd = _spend_cache["usd"]
    finally:
        db.close()
    with _lock:
        _spend_cache.update(at=now, usd=usd)
    return usd


def over_cap() -> bool:
    return config.AI_DAILY_BUDGET_USD > 0 and spent_today() >= config.AI_DAILY_BUDGET_USD


def allow(db: Session, user_id: uuid.UUID, kind: str) -> None:
    """Count one paid action for this person, or refuse it (429) past their daily limit, or (503) when
    the overall cap is reached. Call before doing the paid work."""
    from app.models.usage import AiAction
    if over_cap():
        raise HTTPException(status_code=503, detail=PAUSED)
    limit = LIMITS.get(kind)
    if limit:
        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=24)
        used = db.query(func.count(AiAction.id)).filter(AiAction.user_id == user_id, AiAction.kind == kind,
                                                        AiAction.created_at > since).scalar() or 0
        if used >= limit:
            raise HTTPException(status_code=429, detail=MESSAGES[kind].format(n=limit))
    db.add(AiAction(id=uuid.uuid4(), user_id=user_id, kind=kind))
    db.flush()


@contextmanager
def paid(db: Session, user_id: uuid.UUID, kind: str):
    """allow() + attribute every call inside the block to this person."""
    allow(db, user_id, kind)
    with acting_as(user_id, kind):
        yield
