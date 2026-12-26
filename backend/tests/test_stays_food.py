import uuid
from datetime import timedelta

from app.models.trip import Trip
from app.services import conversation, food, google_places, hotel_prices, llm, planner, stays
from app.services.dates import today_ist

E = llm.Extraction
START = (today_ist() + timedelta(days=10)).isoformat()


def _hotel(pid, name, rating, price=None, count=500):
    p = {"id": pid, "displayName": {"text": name}, "rating": rating, "userRatingCount": count,
         "formattedAddress": name + " Road", "photos": [{"name": "places/{}/photos/abc123".format(pid)}]}
    if price is not None:
        p["priceRange"] = {"startPrice": {"currencyCode": "INR", "units": str(price)},
                           "endPrice": {"currencyCode": "INR", "units": str(price)}}
    return p


HOTELS = [
    _hotel("place_aaaaaaaaaa", "Sea Breeze Resort", 4.6, 4000),
    _hotel("place_bbbbbbbbbb", "Palm Grove Stay", 4.4, 2500),
    _hotel("place_cccccccccc", "Grand Luxe", 4.9, 25000),     # over the nightly cap
    _hotel("place_dddddddddd", "Shanti Homestay", 4.5),       # no Google price -> estimated
    _hotel("place_eeeeeeeeee", "Run Down Lodge", 3.1, 900),   # below the rating floor
]


def _patch_places(monkeypatch, estimates=None):
    stays._cache.clear()
    monkeypatch.setattr(google_places, "search_places", lambda dest, cat, query_term=None: HOTELS)
    monkeypatch.setattr(hotel_prices, "estimate", lambda dest, places, season=None: estimates or {})


# --- time slots -----------------------------------------------------------------------------

def test_infer_time_slots_spreads_unlabelled_items_over_the_day():
    items = [
        planner.PlannedItem(place_name="Hotel", category="hotel", estimated_cost=1000),
        planner.PlannedItem(place_name="Cafe", category="restaurant", estimated_cost=200),
        planner.PlannedItem(place_name="Fort", category="attraction", estimated_cost=100),
        planner.PlannedItem(place_name="Thali", category="restaurant", estimated_cost=300),
        planner.PlannedItem(place_name="Market", category="attraction", estimated_cost=0),
        planner.PlannedItem(place_name="Dinner", category="restaurant", estimated_cost=400, time_slot="night"),
    ]
    assert planner.infer_time_slots(items) == ["morning", "morning", "morning", "afternoon", "evening", "night"]


def test_route_reordering_keeps_time_slots_with_their_position():
    items = [
        planner.PlannedItem(place_name="A", category="attraction", estimated_cost=0, time_slot="morning"),
        planner.PlannedItem(place_name="B", category="attraction", estimated_cost=0, time_slot="afternoon"),
        planner.PlannedItem(place_name="C", category="attraction", estimated_cost=0, time_slot="evening"),
    ]
    coords = {"a": (0.0, 0.0), "b": (0.0, 2.0), "c": (0.0, 1.0)}
    out = planner._reorder_day_items(items, coords)
    assert [i.time_slot for i in out] == ["morning", "afternoon", "evening"]
    assert sorted(i.place_name for i in out) == ["A", "B", "C"]


def test_saved_items_carry_a_time_slot(client, auth, trip):
    days = client.get("/itinerary/" + trip.id, headers=auth.headers).json()["days"]
    slots = [i["time_slot"] for d in days for i in d["items"]]
    assert slots and all(s in planner.TIME_SLOTS for s in slots)


# --- diet slot ------------------------------------------------------------------------------

def test_merge_slots_picks_up_diet_and_recap_shows_it():
    slots, changed, _ = conversation.merge_slots({}, E(diet="veg"))
    assert slots["diet"] == "veg" and changed == {"diet": "veg"}
    full = {"destination": "Jaipur", "budget_total": 20000, "days_count": 3, "start_date": START,
            "preferences": ["culture"], "diet": "veg"}
    assert "Food: Vegetarian" in conversation.recap(full)


def test_generated_trip_stores_the_diet(client, auth, fake_llm):
    sid = str(uuid.uuid4())
    fake_llm.extractions = [
        E(destination="Jaipur", budget_total=20000, days_count=3, start_date=START, preferences=["culture"], diet="veg"),
        E(is_confirmation=True),
    ]
    client.post("/chat", headers=auth.headers, json={"session_id": sid, "message": "Jaipur 3 days 20k veg culture"})
    r = client.post("/chat", headers=auth.headers, json={"session_id": sid, "message": "yes"}).json()
    assert r["trip_id"] and fake_llm.last_slots["diet"] == "veg"
    assert client.get("/trips/" + r["trip_id"], headers=auth.headers).json()["diet"] == "veg"


# --- stays ----------------------------------------------------------------------------------

def test_stay_options_stay_inside_the_nightly_budget(client, auth, trip, monkeypatch):
    _patch_places(monkeypatch, estimates={"shanti homestay": 1800})
    r = client.get("/trips/{}/stays".format(trip.id), headers=auth.headers)
    assert r.status_code == 200, r.text
    body = r.json()
    # sample plan: 2 hotel nights; everything else costs 1100 -> (15000 - 1100) / 2
    assert body["nightly_budget"] == 6950 and body["nights"] == 2
    names = [o["name"] for o in body["options"]]
    assert "Grand Luxe" not in names and "Run Down Lodge" not in names
    assert names[0] == "Hotel Stay 1" and body["options"][0]["is_current"]  # the plan's stay is always listed
    assert set(names[1:]) == {"Sea Breeze Resort", "Palm Grove Stay", "Shanti Homestay"}
    assert all(o["over_budget_by"] == 0 for o in body["options"])
    shanti = next(o for o in body["options"] if o["name"] == "Shanti Homestay")
    assert shanti["price_source"] == "estimate" and shanti["nightly_price"] == 1800
    assert all(o["photos"][0].startswith("/places/photo?") for o in body["options"][1:])
    assert all("booking.com" in o["booking_url"] for o in body["options"])


def test_selecting_a_stay_updates_every_open_night_only(client, auth, trip, db, monkeypatch):
    _patch_places(monkeypatch)
    r = client.post("/trips/{}/stay".format(trip.id), headers=auth.headers,
                    json={"place_id": "place_aaaaaaaaaa", "name": "Sea Breeze Resort", "nightly_price": 4000})
    assert r.status_code == 200, r.text
    assert r.json()["nights_updated"] == 2
    hotels = [i for d in r.json()["days"] for i in d["items"] if i["category"] == "hotel"]
    assert {h["place_name"] for h in hotels} == {"Sea Breeze Resort"} and {h["estimated_cost"] for h in hotels} == {4000}
    assert db.get(Trip, uuid.UUID(trip.id)).stay_place_id == "place_aaaaaaaaaa"

    again = client.get("/trips/{}/stays".format(trip.id), headers=auth.headers).json()
    assert again["options"][0]["name"] == "Sea Breeze Resort" and again["options"][0]["is_current"]


def test_stay_select_rejects_a_malformed_place_id(client, auth, trip):
    r = client.post("/trips/{}/stay".format(trip.id), headers=auth.headers,
                    json={"place_id": "../../etc", "name": "X", "nightly_price": 100})
    assert r.status_code == 422


def test_stays_are_private_to_the_trip_owner(client, trip):
    from tests.conftest import register
    other, _ = register(client)
    assert client.get("/trips/{}/stays".format(trip.id), headers=other).status_code == 404


# --- food near me ---------------------------------------------------------------------------

def test_food_near_me_uses_location_meal_and_diet(client, auth, monkeypatch):
    seen = {}

    def near(query, lat, lon, radius_m=2500.0):
        seen.update(query=query, lat=lat, lon=lon)
        return [
            {"id": "f1", "displayName": {"text": "Good Cafe"}, "rating": 4.7, "userRatingCount": 900, "location": {"latitude": 1, "longitude": 2}},
            {"id": "f2", "displayName": {"text": "Meh Diner"}, "rating": 3.2},
        ]

    monkeypatch.setattr(google_places, "search_near", near)
    r = client.get("/places/food-nearby", headers=auth.headers, params={"meal": "breakfast", "diet": "veg", "lat": 26.9, "lon": 75.8})
    assert r.status_code == 200, r.text
    body = r.json()
    assert seen["query"] == "pure veg breakfast cafe" and seen["lat"] == 26.9
    assert body["meal"] == "breakfast" and [p["name"] for p in body["places"]] == ["Good Cafe"]


def test_food_near_me_needs_a_location_or_destination(client, auth):
    assert client.get("/places/food-nearby", headers=auth.headers).status_code == 422


def test_food_tool_in_chat_searches_near_the_shared_location(db, trip, monkeypatch):
    from app.services import assistant
    owned = db.get(Trip, uuid.UUID(trip.id))
    owned.diet = "non_veg"
    calls = {}
    monkeypatch.setattr(food, "nearby", lambda meal, diet, lat, lon, destination=None, limit=6: calls.update(
        meal=meal, diet=diet, lat=lat, lon=lon) or {"meal": meal or "dinner", "diet": diet, "places": []})
    out = assistant.Outcome()
    msg, err = assistant._run_tool(db, owned, "find_food_nearby", {"meal": "dinner"}, out, location=(15.5, 73.8))
    assert not err and out.actions == ["find_food_nearby"]
    assert calls == {"meal": "dinner", "diet": "non_veg", "lat": 15.5, "lon": 73.8}
    assert "current location" in msg


def test_session_for_trip_reuses_or_creates_a_post_plan_session(client, auth, trip):
    a = client.post("/chat/trip/" + trip.id, headers=auth.headers).json()["session_id"]
    b = client.post("/chat/trip/" + trip.id, headers=auth.headers).json()["session_id"]
    assert a == b
    hist = client.get("/chat/" + a, headers=auth.headers).json()
    assert hist["state"] == "POST_PLAN" and hist["trip_id"] == trip.id


def test_the_stay_is_saved_first_in_the_morning(client, db, auth, trip):
    from app.models.day import Day
    from app.models.itinerary_item import ItineraryItem
    import uuid as _uuid
    day = db.query(Day).filter(Day.trip_id == _uuid.UUID(trip.id), Day.day_number == 1).one()
    items = db.query(ItineraryItem).filter(ItineraryItem.day_id == day.id).order_by(ItineraryItem.order_in_day).all()
    assert items[0].category == "hotel" and items[0].time_slot == "morning"


def test_stays_are_never_blank_on_a_tight_budget(client, auth, trip, db, monkeypatch):
    """Everything Google finds costs more than the budget leaves: show the current stay plus the
    nearest options, each marked with what it would add."""
    from app.models.itinerary_item import ItineraryItem
    from app.models.day import Day
    hotels = (db.query(ItineraryItem).join(Day, ItineraryItem.day_id == Day.id)
              .filter(Day.trip_id == uuid.UUID(trip.id), ItineraryItem.category == "hotel").all())
    for h in hotels:
        h.place_name, h.estimated_cost = "Zostel Goa", 700
    db.flush()
    t = db.get(Trip, uuid.UUID(trip.id))
    t.budget_total = 2600  # 1100 of other costs + 2 nights at ~750
    db.flush()
    _patch_places(monkeypatch)
    body = client.get("/trips/{}/stays".format(trip.id), headers=auth.headers).json()
    names = [o["name"] for o in body["options"]]
    assert names[0] == "Zostel Goa" and body["options"][0]["is_current"] and body["options"][0]["over_budget_by"] == 0
    near = [o for o in body["options"] if not o["is_current"]]
    assert near and all(o["over_budget_by"] > 0 for o in near) and "Grand Luxe" not in names
