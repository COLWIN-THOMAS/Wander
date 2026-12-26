"""Destination know-how (safety, fair prices, etiquette) and the end-of-trip story. Each is one small
LLM call, generated on first request and stored on the trip so it is never paid for twice."""
import datetime
import json
from typing import List

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import config
from app.models.trip import Trip
from app.services import dates, llm
from app.services.itinerary_view import load_days, spend_total

# Never generated: national numbers are fixed, and a model must not invent phone numbers.
EMERGENCY = [
    {"name": "All emergencies", "number": "112"},
    {"name": "Police", "number": "100"},
    {"name": "Ambulance", "number": "108"},
    {"name": "Fire", "number": "101"},
    {"name": "Women's helpline", "number": "1091"},
    {"name": "Tourist helpline (24×7, multilingual)", "number": "1800-11-1363"},
]


class FairPrice(BaseModel):
    item: str
    price: str


class Tips(BaseModel):
    summary: str
    scams: List[str]
    fair_prices: List[FairPrice]
    etiquette: List[str]
    safety: List[str]
    must_eat: List[str]
    pack: List[str]


TIPS_SYSTEM = """You are a seasoned, honest local guide for travellers in India. For the destination given, write practical,
specific advice a first-time visitor would thank you for. Rules:
- summary: one warm sentence about the place and the season if a month is given.
- scams: 3-5 real, common tourist scams or traps there, each with how to avoid it.
- fair_prices: 4-6 everyday things with a fair local price range in rupees (auto/cab per km or a typical ride, water bottle, street snack, a local meal, entry to the top sight).
- etiquette: 3-5 local customs (dress at religious sites, shoes, photography, tipping, greetings).
- safety: 3-5 concrete safety tips (areas or times to avoid, traffic, altitude, water, sun, wildlife) relevant to THIS place.
- must_eat: 3-5 dishes the place is famous for{diet_rule}.
- pack: 3-5 things to pack for this place and season.
Short sentences. Never include phone numbers or website addresses."""


def tips(db: Session, trip: Trip, force: bool = False) -> dict:
    if trip.tips and not force:
        return dict(trip.tips, emergency=EMERGENCY)
    places = trip.cities or [trip.destination]
    month = trip.start_date.strftime("%B") if trip.start_date else None
    diet_rule = " - vegetarian dishes only" if trip.diet == "veg" else ""
    client = llm.get_client()
    resp = llm.call_api(lambda: client.messages.parse(
        model=config.CHAT_MODEL,
        max_tokens=1500,
        system=TIPS_SYSTEM.format(diet_rule=diet_rule),
        messages=[{"role": "user", "content": "<destination>{}</destination>\n<month>{}</month>".format(
            llm.wrap_user_text(", ".join(places)), month or "not decided")}],
        output_format=Tips,
    ))
    if resp.parsed_output is None:
        raise llm.LLMUnavailable("No tips came back")
    data = resp.parsed_output.model_dump()
    data["generated_at"] = datetime.datetime.utcnow().isoformat()
    trip.tips = data
    db.commit()
    return dict(data, emergency=EMERGENCY)


STORY_SYSTEM = """You write a short, warm travel-diary story of someone's trip, in second person ("You started your morning...").
Use only the facts given (places marked visited, days, what was spent). 3 short paragraphs, about 180 words in all, no headings,
no lists, no emojis. Mention 3-6 of the real places by name, the rhythm of the days, and end with one line about the money:
how the actual spend compared with the budget, kindly. If little was marked visited, write about the plan as the trip they set out on."""


def story(db: Session, trip: Trip, force: bool = False) -> str:
    if trip.story and not force:
        return trip.story
    days = load_days(db, trip.id)
    facts = []
    for d in days:
        done = [i["place_name"] for i in d["items"] if i["visited"] and i["category"] != "transport"]
        planned = [i["place_name"] for i in d["items"] if i["category"] in ("attraction", "restaurant")]
        facts.append({
            "day": d["day_number"],
            "date": dates.pretty(d["date"]) if d["date"] else None,
            "city": d.get("city"),
            "visited": done,
            "planned": planned[:6],
            "spent": round(d["spend_so_far"]),
        })
    payload = {
        "destination": trip.destination,
        "budget": float(trip.budget_total),
        "spent_total": spend_total(db, trip.id),
        "companions": trip.companions or [],
        "days": facts,
    }
    client = llm.get_client()
    resp = llm.call_api(lambda: client.messages.create(
        model=config.CHAT_MODEL, max_tokens=700, system=STORY_SYSTEM,
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)}],
    ))
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    if not text:
        raise llm.LLMUnavailable("No story came back")
    trip.story = text
    db.commit()
    return text
