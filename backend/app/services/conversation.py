"""The chat state machine (see docs/conversation-flow.md).

States: COLLECTING -> CONFIRM -> (GENERATE_PLAN) -> POST_PLAN, with FALLBACK reported for turns
that produced no usable details. LLM calls happen only for extraction, fallback and planning;
all other replies are deterministic templates to keep cost and latency low.
"""
import logging
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app import config
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.models.trip import Trip
from app.models.user import User
from app.schemas.trip import clean_preferences
from app.services import assistant, dates, llm, planner, progress, analytics, longtrip
from app.services.itinerary_view import load_days
from app.services import usage

log = logging.getLogger(__name__)

SLOT_ORDER = ["destination", "budget_total", "days_count", "start_date", "preferences"]
MAX_LLM_FALLBACKS = 2  # consecutive; after that, a canned reprompt (no API cost)
MAX_BUDGET = 10_000_000

QUESTIONS = {
    "destination": "So, where is your heart set on going?",
    "budget_total": "And roughly how much would you like to spend on the whole trip, in rupees?",
    "days_count": "How many days do you have for it, and how many of you are going?",
    "start_date": "When would you like to set off? Pick a date on the calendar or just tell me, like \"15 Dec\". Not decided yet? That's completely fine too.",
    "preferences": "Now the fun part. What do you love doing on a trip: food, adventure, culture, beaches, nightlife, shopping? And do you eat veg or non-veg?",
}

OPENERS = ["Lovely", "Perfect", "Wonderful", "Great", "Noted", "Sounds good"]
DIET_LABEL = {"veg": "Vegetarian", "non_veg": "Non-veg", "any": "Anything goes"}


def inr(amount: float) -> str:
    s = str(int(round(amount)))
    if len(s) > 3:
        head, tail, groups = s[:-3], s[-3:], []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return "₹" + s


def missing_slots(slots: dict) -> List[str]:
    return [k for k in SLOT_ORDER if not slots.get(k)]


def describe(field: str, value) -> str:
    if field == "destination":
        return "{} it is".format(value)
    if field == "budget_total":
        return "a budget of {}".format(inr(value))
    if field == "days_count":
        return "{} day{}".format(value, "" if value == 1 else "s")
    if field == "start_date":
        if value == dates.UNDECIDED:
            return "dates not fixed yet"
        return "starting {}".format(dates.pretty(dates.parse_iso(value)))
    if field == "travellers":
        return "just you" if value == 1 else "{} of you".format(value)
    if field == "origin":
        return "leaving from {}".format(value)
    if field == "diet":
        return {"veg": "vegetarian food", "non_veg": "non-veg food", "any": "any food"}.get(value, value)
    return "you're into {}".format(", ".join(value))


def dates_line(slots: dict) -> str:
    start = dates.parse_iso(slots.get("start_date")) if slots.get("start_date") != dates.UNDECIDED else None
    if start is None:
        return "Not fixed yet (you can add them later)"
    return dates.pretty_range(start, slots["days_count"])


def travellers_line(slots: dict) -> str:
    n = int(slots.get("travellers") or 1)
    return "Just you" if n == 1 else "{} people (costs are for everyone)".format(n)


def recap(slots: dict) -> str:
    return (
        "Here's what I have:\n"
        "• Destination: {}\n• Budget: {}\n• Travellers: {}\n• Days: {}\n• Dates: {}\n• Interests: {}\n• Food: {}\n\n"
        "If it all looks right, tap Build my plan (or just say \"yes\"). Want something different? Tell me what to change."
    ).format(
        slots["destination"], inr(slots["budget_total"]), travellers_line(slots), slots["days_count"], dates_line(slots),
        ", ".join(slots["preferences"]), DIET_LABEL.get(slots.get("diet") or "any", "Anything goes"),
    ) if not slots.get("origin") else recap({k: v for k, v in slots.items() if k != "origin"}).replace(
        "• Days:", "• From: {}\n• Days:".format(slots["origin"]), 1)


def _ack(message: str, changed: dict) -> str:
    opener = OPENERS[sum(map(ord, message)) % len(OPENERS)]
    parts = [describe(k, v) for k, v in changed.items()]
    joined = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return "{}! {}.".format(opener, joined[0].upper() + joined[1:])


def merge_slots(slots: dict, extraction: llm.Extraction) -> Tuple[dict, dict, List[str]]:
    """Validate what the LLM extracted and merge it. Returns (new_slots, changed_fields, error_messages)."""
    new, changed, errors = dict(slots), {}, []

    dest = (extraction.destination or "").strip()
    if dest:
        if 2 <= len(dest) <= 100:
            if dest != new.get("destination"):
                new["destination"], changed["destination"] = dest, dest
        else:
            errors.append("That destination doesn't look right.")

    if extraction.budget_total is not None:
        b = float(extraction.budget_total)
        if 0 < b <= MAX_BUDGET:
            if b != new.get("budget_total"):
                new["budget_total"], changed["budget_total"] = b, b
        else:
            errors.append("Please give a budget between ₹1 and {}.".format(inr(MAX_BUDGET)))

    if extraction.days_count is not None:
        d = int(extraction.days_count)
        if 1 <= d <= 30:
            if d != new.get("days_count"):
                new["days_count"], changed["days_count"] = d, d
        else:
            errors.append("I can plan trips of 1 to 30 days.")

    if extraction.start_date:
        start = dates.parse_iso(extraction.start_date)
        if start is None:
            errors.append("I couldn't read that date - try something like 15 Nov.")
        else:
            problem = dates.check_new_trip_date(start)
            if problem:
                errors.append(problem)
            elif start.isoformat() != new.get("start_date"):
                new["start_date"], changed["start_date"] = start.isoformat(), start.isoformat()
    elif extraction.dates_undecided and new.get("start_date") != dates.UNDECIDED:
        new["start_date"], changed["start_date"] = dates.UNDECIDED, dates.UNDECIDED

    if extraction.preferences is not None:
        prefs = clean_preferences(extraction.preferences)
        if prefs and prefs != new.get("preferences"):
            new["preferences"], changed["preferences"] = prefs, prefs

    cities = [c.strip() for c in (extraction.cities or []) if c and c.strip()][:5]
    if len(cities) >= 2:
        joined = " → ".join(cities)
        if cities != new.get("cities"):
            new["cities"], new["destination"] = cities, joined
            changed["destination"] = joined
    elif "destination" in changed:
        new.pop("cities", None)  # a single new destination replaces an earlier multi-city route

    origin = (extraction.origin or "").strip()
    if 2 <= len(origin) <= 100 and origin != new.get("origin"):
        new["origin"], changed["origin"] = origin, origin

    if extraction.travellers is not None:
        n = int(extraction.travellers)
        if 1 <= n <= 20:
            if n != new.get("travellers"):
                new["travellers"], changed["travellers"] = n, n
        else:
            errors.append("I can plan for 1 to 20 travellers.")

    if extraction.diet and extraction.diet != new.get("diet"):
        new["diet"], changed["diet"] = extraction.diet, extraction.diet

    return new, changed, errors


def next_field(session: ChatSession) -> Optional[str]:
    """Which detail the assistant is currently asking for (drives the calendar button in the app)."""
    if session.state not in ("COLLECTING", "FALLBACK"):
        return None
    missing = missing_slots(session.slots or {})
    return missing[0] if missing else None


def _get_session(db: Session, user: User, session_id: uuid.UUID) -> ChatSession:
    session = db.query(ChatSession).filter(ChatSession.id == session_id).with_for_update().first()
    if session is None:
        session = ChatSession(id=session_id, user_id=user.id, state="COLLECTING", slots={}, fallback_count=0)
        db.add(session)
        db.flush()
    elif session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


def _enforce_daily_limit(db: Session, user: User) -> None:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    used = (
        db.query(func.count(ChatMessage.id))
        .join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .filter(ChatSession.user_id == user.id, ChatMessage.role == "user", ChatMessage.created_at > since)
        .scalar()
    )
    if used >= config.MAX_MESSAGES_PER_DAY:
        raise HTTPException(status_code=429, detail="Daily message limit reached. Please try again tomorrow.")


def load_history(db: Session, session_id: uuid.UUID, limit: int = 12) -> List[dict]:
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.seq.desc())
        .limit(limit)
        .all()
    )
    return [{"role": r.role, "content": r.content} for r in reversed(rows)]


def _ask_next(slots: dict) -> str:
    field = missing_slots(slots)[0]
    if field == "preferences" and slots.get("diet"):
        return "Now the fun part. What do you love doing on a trip: food, adventure, culture, beaches, nightlife, shopping?"
    return QUESTIONS[field]


_PER_DAY = re.compile(r"per\s*day|a\s*day|/\s*day|daily|each\s*day|every\s*day|per\s*night|a\s*night", re.I)


def stated_amounts(message: str) -> List[float]:
    """Rupee amounts written in the message: "15000", "15,000", "15k", "1.5 lakh", "2L"."""
    out = []
    for num, unit in re.findall(r"(\d+(?:[.,]\d+)*)\s*(k|lakh|lac|l)?\b", message, re.I):
        try:
            value = float(num.replace(",", "")) if "," in num else float(num)
        except ValueError:
            continue
        unit = (unit or "").lower()
        out.append(value * (1000 if unit == "k" else 100000 if unit in ("lakh", "lac", "l") else 1))
    return out


def _keep_stated_total(extraction: llm.Extraction, message: str, slots: dict) -> None:
    """Guard against the model multiplying a plain total by the number of days ("budget 15000" for
    3 days read as 45000). Only a message that says "per day" may be multiplied."""
    b = extraction.budget_total
    days = extraction.days_count or slots.get("days_count")
    if not b or not days or days < 2 or _PER_DAY.search(message):
        return
    stated = stated_amounts(message)
    if b not in stated and any(abs(b - a * days) < 1 for a in stated):
        extraction.budget_total = b / days


def _collecting_turn(db, session, history, message) -> dict:
    """COLLECTING and CONFIRM share one path: extract, merge, then decide."""
    state = session.state
    extraction = llm.extract_slots(state, session.slots, history, message)
    _keep_stated_total(extraction, message, session.slots)
    slots, changed, errors = merge_slots(session.slots, extraction)
    is_confirm = state == "CONFIRM" and extraction.is_confirmation and not changed and not missing_slots(slots)

    if is_confirm:
        return _generate(db, session, slots)

    if changed:
        session.slots, session.fallback_count = slots, 0
        planner.prefetch(slots)  # start finding places while we keep chatting
        ack = _ack(message, changed)
        if errors:
            ack += " " + " ".join(errors)
        if not missing_slots(slots):
            session.state = "CONFIRM"
            return {"reply": ack + "\n\n" + recap(slots), "state": "CONFIRM", "extracted": changed}
        session.state = "COLLECTING"
        return {"reply": ack + " " + _ask_next(slots), "state": "COLLECTING", "extracted": changed}

    if errors:  # understood but invalid values: not a fallback
        session.fallback_count = 0
        follow = recap(slots) if state == "CONFIRM" else _ask_next(slots)
        return {"reply": " ".join(errors) + " " + follow, "state": state, "extracted": None}

    return _fallback(session, history, message)


def _fallback(session, history, message) -> dict:
    state = session.state
    steer = recap(session.slots) if state == "CONFIRM" else _ask_next(session.slots)
    if session.fallback_count < MAX_LLM_FALLBACKS:
        reply = llm.fallback_reply(state, session.slots, history, message)
        text = (reply + "\n\n" + steer) if reply else "Sorry, I didn't quite catch that. " + steer
    else:
        text = "Sorry, I didn't quite catch that. " + steer
    session.fallback_count += 1
    return {"reply": text, "state": "FALLBACK", "extracted": None}


def progress_key(user_id, session_id) -> str:
    """Scoped to the user, so nobody can watch someone else's trip being built."""
    return "{}:{}".format(user_id, session_id)


def _too_tight(slots) -> Optional[str]:
    """Below what even hostel beds, street food and buses cost: say so now, without a paid planner call."""
    least = planner.minimum_budget(slots)
    if float(slots.get("budget_total") or 0) >= least:
        return None
    people = int(slots.get("travellers") or 1)
    who = "" if people == 1 else " for {} people".format(people)
    return ("{} for {} days in {}{} is below what even the leanest trip costs – hostel beds, street food and buses come to "
            "about {}. Want me to plan with {}, or make it fewer days?").format(
        inr(slots["budget_total"]), slots["days_count"], slots["destination"], who, inr(least), inr(least))


def _plan_props(slots) -> dict:
    return {"destination": slots.get("destination"), "days": slots.get("days_count"), "travellers": int(slots.get("travellers") or 1),
            "budget": float(slots.get("budget_total") or 0), "style": planner.budget_style(slots),
            "dated": bool(slots.get("start_date") and slots.get("start_date") != dates.UNDECIDED)}


def _generate(db, session, slots) -> dict:
    tight = _too_tight(slots)
    if tight:
        session.slots = slots
        analytics.track(db, session.user_id, "plan_failed", reason="too_tight", **_plan_props(slots))
        return {"reply": tight, "state": "CONFIRM", "extracted": None}
    try:
        usage.allow(db, session.user_id, "plan")  # daily plan limit + the overall AI budget
    except HTTPException as e:
        session.slots = slots
        analytics.track(db, session.user_id, "plan_failed", reason="limit", **_plan_props(slots))
        return {"reply": e.detail, "state": "CONFIRM", "extracted": None}
    started = time.time()
    db.commit()  # don't hold a database connection open through the slow Google/Claude calls
    if longtrip.is_long(slots):
        result = _generate_long(db, session, slots, started)
        if result is not None:
            return result
    try:
        with progress.tracking(progress_key(session.user_id, session.id)), usage.acting_as(session.user_id, "plan"):
            plan = planner.create_plan(slots)
            progress.stage("saving", "Putting it all together…")
    except planner.PlanError as e:
        return _plan_failed(db, session, slots, e)

    trip = _new_trip(db, session, slots)
    planner.save_plan(db, trip, plan)
    _attach(db, session, slots, trip)
    total = planner.plan_total(plan)
    analytics.track(db, session.user_id, "plan_created", total=round(total), secs=round(time.time() - started, 1),
                    checks=len(getattr(plan, "_checks", []) or []), **_plan_props(slots))
    when = " ({})".format(dates.pretty_range(trip.start_date, trip.days_count)) if trip.start_date else ""
    reply = (
        "Your {}-day {} trip{} is ready! It comes to about {} of your {} budget. "
        "Every day runs from morning to night, with the must-see sights and a stay you can keep or change. "
        "Nothing is set in stone: swap, add or skip any stop whenever you like, or just ask me."
    ).format(slots["days_count"], slots["destination"], when, inr(total), inr(slots["budget_total"]))
    return {"reply": reply, "state": "GENERATE_PLAN", "extracted": None, "trip": trip, "plan_changed": True}


def _plan_failed(db, session, slots, e: "planner.PlanError") -> dict:
    session.slots = slots
    analytics.track(db, session.user_id, "plan_failed", reason="over_budget" if e.cheapest else "invalid", **_plan_props(slots))
    if e.cheapest:
        # round up to a friendly number they can just say yes to
        ask = int(-(-e.cheapest // 500) * 500)
        reply = ("The leanest good plan I could make for {} days in {} comes to about {} – a little over your {}. "
                 "Want me to plan with {}, or make it fewer days?").format(
            slots["days_count"], slots["destination"], inr(e.cheapest), inr(slots["budget_total"]), inr(ask), inr(ask))
    else:
        reply = ("I couldn't fit a good plan for {} days in {} within {}. "
                 "Try a higher budget or fewer days – tell me what to change.").format(
            slots["days_count"], slots["destination"], inr(slots["budget_total"]))
    return {"reply": reply, "state": "CONFIRM", "extracted": None}


def _new_trip(db, session, slots) -> Trip:
    trip = Trip(
        user_id=session.user_id,
        destination=slots["destination"],
        budget_total=slots["budget_total"],
        days_count=slots["days_count"],
        start_date=(None if slots.get("start_date") in (None, dates.UNDECIDED) else dates.parse_iso(slots["start_date"])),
        preferences=slots["preferences"],
        diet=slots.get("diet"),
        travellers=int(slots.get("travellers") or 1),
        cities=slots.get("cities"),
        origin=slots.get("origin"),
    )
    db.add(trip)
    db.flush()
    return trip


def _attach(db, session, slots, trip) -> None:
    session.slots, session.trip_id, session.state, session.fallback_count = slots, trip.id, "POST_PLAN", 0
    db.execute(update(ChatMessage).where(ChatMessage.session_id == session.id).values(trip_id=trip.id))


def _generate_long(db, session, slots, started) -> Optional[dict]:
    """A long trip: map it into bases, plan the first base's days now and the rest in the background.
    None when the region can't be split into bases (then it's planned in one go)."""
    trip = None
    try:
        with progress.tracking(progress_key(session.user_id, session.id)), usage.acting_as(session.user_id, "plan"):
            progress.stage("routing", "Mapping {} into areas to stay in…".format(slots["destination"]))
            route = longtrip.route_for(slots)
            if len(route) < 2:
                return None
            progress.highlights(list(dict.fromkeys(s.base for s in route)))
            trip = _new_trip(db, session, slots)
            first = longtrip.start(db, trip, slots, route, session.user_id)
            progress.stage("saving", "Days {}-{} in {} are ready - planning the rest…".format(route[0].from_day, route[0].to_day, route[0].base))
    except planner.PlanError as e:
        if trip is not None:
            db.delete(trip)
            db.flush()
        return _plan_failed(db, session, slots, e)
    except Exception as e:  # noqa: BLE001 - mapping trouble: plan it the usual way instead
        log.warning("long trip mapping failed for %s: %s", slots.get("destination"), e)
        if trip is not None:
            db.delete(trip)
            db.flush()
        return None
    _attach(db, session, slots, trip)
    analytics.track(db, session.user_id, "plan_created", total=round(planner.plan_total(first)), secs=round(time.time() - started, 1),
                    checks=len(getattr(first, "_checks", []) or []), long=True, bases=len(route), **_plan_props(slots))
    bases: list = []  # consecutive chunks in one base are one stay
    for s in route:
        if bases and bases[-1][0] == s.base:
            bases[-1][1] += s.days
        else:
            bases.append([s.base, s.days])
    others = [b for b, _ in bases[1:]]
    if route[0].to_day < bases[0][1]:
        others.insert(0, "the rest of {}".format(bases[0][0]))
    reply = (
        "Your {}-day {} trip is taking shape! I've split it into {} bases so you stay a few nights in each and explore "
        "around it: {}. {} in {} {} ready now, and I'm planning {} at the same time - they'll appear on your "
        "trip in a minute or two."
    ).format(slots["days_count"], slots["destination"], len(bases), " → ".join("{} ({} days)".format(b, n) for b, n in bases),
             "Day {}".format(route[0].from_day) if route[0].from_day == route[0].to_day else "Days {}-{}".format(route[0].from_day, route[0].to_day),
             route[0].base, "is" if route[0].from_day == route[0].to_day else "are", ", ".join(others))
    return {"reply": reply, "state": "GENERATE_PLAN", "extracted": None, "trip": trip, "plan_changed": True}


def _post_plan_turn(db, session, history, message, location=None) -> dict:
    trip = db.get(Trip, session.trip_id) if session.trip_id else None
    if trip is None:  # trip was deleted: fall back to the recap so the user can regenerate
        session.state = "CONFIRM"
        return _collecting_turn(db, session, history, message)
    text, outcome = assistant.handle(db, trip, history, message, location=location)
    return {"reply": text, "state": "POST_PLAN", "extracted": None, "trip": trip,
            "plan_changed": outcome.itinerary_changed, "actions": outcome.actions}


def handle_turn(db: Session, user: User, session_id: uuid.UUID, message: str,
                location: Optional[Tuple[float, float]] = None) -> dict:
    session = _get_session(db, user, session_id)
    _enforce_daily_limit(db, user)
    history = load_history(db, session.id)

    user_msg = ChatMessage(session_id=session.id, trip_id=session.trip_id, role="user", content=message)
    db.add(user_msg)
    db.flush()

    if session.state == "POST_PLAN":
        usage.allow(db, user.id, "ask")  # a question to Ava about the trip
        with usage.acting_as(user.id, "ask"):
            result = _post_plan_turn(db, session, history, message, location)
    else:
        with usage.acting_as(user.id, "chat"):
            result = _collecting_turn(db, session, history, message)

    user_msg.extracted_fields = result.get("extracted")
    db.add(ChatMessage(session_id=session.id, trip_id=session.trip_id, role="assistant", content=result["reply"]))
    db.commit()

    itinerary = None
    if result.get("plan_changed") and result.get("trip") is not None:
        itinerary = {"days": load_days(db, result["trip"].id)}

    return {
        "session_id": session.id,
        "reply_text": result["reply"],
        "conversation_state": result["state"],
        "extracted_fields": session.slots,
        "next_field": next_field(session),
        "trip_id": session.trip_id,
        "itinerary": itinerary,
        "actions": result.get("actions", []),
    }


def form_slots(form: dict) -> Tuple[dict, List[str]]:
    """The quick form's fields, checked with exactly the same rules as the chat."""
    start = form.get("start_date")
    extraction = llm.Extraction(
        destination=form.get("destination"),
        budget_total=form.get("budget_total"),
        days_count=form.get("days_count"),
        start_date=start.isoformat() if hasattr(start, "isoformat") else start,
        dates_undecided=not start,
        preferences=form.get("preferences") or None,
        diet=form.get("diet"),
        travellers=form.get("travellers"),
        origin=form.get("origin"),
    )
    slots, _, errors = merge_slots({}, extraction)
    if not slots.get("preferences"):
        slots["preferences"] = ["sightseeing", "food"]  # nothing ticked: a well-rounded trip
    slots.setdefault("travellers", 1)
    return slots, errors


def quick_plan(db: Session, user: User, session_id: uuid.UUID, form: dict) -> dict:
    """Build a trip straight from the quick form: no back-and-forth, no chat model calls."""
    session = _get_session(db, user, session_id)
    if session.state == "POST_PLAN":
        raise HTTPException(status_code=409, detail="This planning session already made a trip. Start a new one.")
    _enforce_daily_limit(db, user)
    slots, errors = form_slots(form)
    missing = [f for f in ("destination", "budget_total", "days_count") if not slots.get(f)]
    if errors or missing:
        raise HTTPException(status_code=422, detail=" ".join(errors) or "Please fill in where, budget and days.")

    summary = "{} for {} day{}, {} budget, {}.".format(
        slots["destination"], slots["days_count"], "" if slots["days_count"] == 1 else "s",
        inr(slots["budget_total"]), travellers_line(slots).split(" (")[0].lower())
    db.add(ChatMessage(session_id=session.id, role="user", content="Quick plan: " + summary))
    session.slots, session.state = slots, "CONFIRM"
    db.flush()
    result = _generate(db, session, slots)
    db.add(ChatMessage(session_id=session.id, trip_id=session.trip_id, role="assistant", content=result["reply"]))
    db.commit()
    return {
        "session_id": session.id,
        "reply_text": result["reply"],
        "conversation_state": result["state"],
        "extracted_fields": session.slots,
        "next_field": next_field(session),
        "trip_id": session.trip_id,
        "itinerary": None,
        "actions": [],
    }
