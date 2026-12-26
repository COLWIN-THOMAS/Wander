import uuid

import pytest

from app.models.day import Day
from app.models.trip import Trip
from app.services import conversation, getting_there, insights, llm, planner, rain, split, weather
from tests.conftest import register

E = llm.Extraction

PLACES = {
    "delhi": {"name": "Delhi", "latitude": 28.61, "longitude": 77.21},
    "jaipur": {"name": "Jaipur", "latitude": 26.91, "longitude": 75.79},
    "goa": {"name": "Goa", "latitude": 15.50, "longitude": 73.83},
    "rishikesh": {"name": "Rishikesh", "latitude": 30.09, "longitude": 78.27},
}


@pytest.fixture()
def geo(monkeypatch):
    def fake(place):
        hit = PLACES.get(place.strip().lower())
        if not hit:
            raise weather.WeatherError("Could not locate '{}'".format(place))
        return hit
    monkeypatch.setattr(weather, "geocode", fake)


# --- getting there ------------------------------------------------------------------------------

def test_long_trip_compares_flight_train_bus_and_flags_cheapest_and_fastest(geo):
    out = getting_there.compare("Delhi", "Goa", None)
    modes = {m["mode"]: m for m in out["modes"]}
    assert set(modes) == {"flight", "train"}  # too far for a bus or cab
    assert modes["flight"]["fastest"] and modes["train"]["cheapest"]
    assert "DEL" in modes["flight"]["detail"] and "GOI" in modes["flight"]["detail"]
    sky = next(l for l in modes["flight"]["links"] if l["name"] == "Skyscanner")
    assert "/del/goi/" in sky["url"]
    assert out["distance_km"] > 1400 and "not live prices" in out["disclaimer"]


def test_short_trip_offers_road_options_and_no_flight(geo):
    out = getting_there.compare("Delhi", "Jaipur", None)
    modes = {m["mode"] for m in out["modes"]}
    assert modes == {"train", "bus", "cab"}
    bus = next(m for m in out["modes"] if m["mode"] == "bus")
    assert any("redbus.in/bus-tickets/delhi-to-jaipur" in l["url"] for l in bus["links"])


def test_places_without_an_airport_use_the_nearest_one(geo):
    out = getting_there.compare("Goa", "Rishikesh", None)
    flight = next(m for m in out["modes"] if m["mode"] == "flight")
    assert "DED" in flight["detail"] and "Nearest airport" in flight["detail"]


def test_getting_there_endpoint_remembers_origin(client, auth, trip, geo):
    assert client.get("/trips/{}/getting-there".format(trip.id), headers=auth.headers).status_code == 422
    assert client.put("/trips/{}/origin".format(trip.id), headers=auth.headers, json={"origin": "Delhi"}).status_code == 200
    r = client.get("/trips/{}/getting-there".format(trip.id), headers=auth.headers)
    assert r.status_code == 200 and r.json()["origin"] == "Delhi" and r.json()["destination"] == "Goa"


def test_unknown_place_is_a_friendly_422(client, auth, trip, geo):
    r = client.get("/trips/{}/getting-there".format(trip.id), headers=auth.headers, params={"origin": "Atlantis"})
    assert r.status_code == 422 and "map" in r.json()["detail"]


# --- splitting costs --------------------------------------------------------------------------------

def test_split_settles_with_the_fewest_payments(client, auth, trip):
    r = client.put("/trips/{}/companions".format(trip.id), headers=auth.headers, json={"names": ["Asha", " asha ", "Ravi", "you"]})
    assert r.json()["people"] == ["You", "Asha", "Ravi"]
    post = lambda body: client.post("/tracker/{}/expense".format(trip.id), headers=auth.headers, json=body)  # noqa: E731
    assert post({"amount": 3000, "note": "hotel"}).status_code == 201                     # You paid, split 3 ways
    assert post({"amount": 600, "paid_by": "asha", "note": "dinner"}).status_code == 201  # Asha paid, split 3 ways
    assert post({"amount": 400, "paid_by": "Ravi", "split_between": ["Ravi", "Asha"]}).status_code == 201
    s = client.get("/trips/{}/split".format(trip.id), headers=auth.headers).json()
    assert s["total"] == 4000
    assert s["paid"] == {"You": 3000, "Asha": 600, "Ravi": 400}
    assert s["net"]["You"] == 1800 and round(s["net"]["Asha"]) == -800 and round(s["net"]["Ravi"]) == -1000
    assert sorted((t["from"], t["to"], t["amount"]) for t in s["transfers"]) == [("Asha", "You", 800), ("Ravi", "You", 1000)]


def test_expense_payer_must_be_on_the_trip(client, auth, trip):
    r = client.post("/tracker/{}/expense".format(trip.id), headers=auth.headers, json={"amount": 100, "paid_by": "Stranger"})
    assert r.status_code == 422


def test_clean_names_dedupes_and_drops_you():
    assert split.clean_names(["  Meera  K ", "meera k", "YOU", "", "Dev"]) == ["Meera K", "Dev"]


# --- sharing --------------------------------------------------------------------------------------

def test_share_link_shows_the_plan_without_money_and_can_be_turned_off(client, auth, trip):
    token = client.post("/trips/{}/share".format(trip.id), headers=auth.headers).json()["token"]
    assert client.post("/trips/{}/share".format(trip.id), headers=auth.headers).json()["token"] == token
    pub = client.get("/public/trips/" + token)
    assert pub.status_code == 200
    body = pub.json()
    assert body["destination"] == "Goa" and body["days"][0]["items"]
    text = str(body)
    assert "budget" not in text and "estimated_cost" not in text and "actual_cost" not in text
    assert client.delete("/trips/{}/share".format(trip.id), headers=auth.headers).status_code == 204
    assert client.get("/public/trips/" + token).status_code == 404


# --- rain-aware days ---------------------------------------------------------------------------------

def test_outdoor_detection():
    assert rain.is_outdoor("Baga Beach") and rain.is_outdoor("Amber Fort") and rain.is_outdoor("Dudhsagar Falls")
    assert not rain.is_outdoor("City Palace Museum") and not rain.is_outdoor("Fish Curry Rice")


def test_rain_risk_flags_wet_days_with_outdoor_stops(client, auth, trip, monkeypatch):
    monkeypatch.setattr(weather, "forecast_for", lambda dest, days, start_date=None: {"days": [
        {"day_number": 1, "precipitation_probability": 85, "condition": "Rain"},
        {"day_number": 2, "precipitation_probability": 10, "condition": "Clear"},
    ]})
    r = client.get("/itinerary/{}/rain-risk".format(trip.id), headers=auth.headers).json()
    assert r["days"] == [{"day_number": 1, "probability": 85, "condition": "Rain", "outdoor_items": ["Baga Beach"]}]


def test_rain_swap_replaces_only_outdoor_stops(client, auth, trip, monkeypatch):
    seen = {}

    def fake(dest, category, max_cost, avoid, reason=None, diet=None, travellers=1):
        seen["reason"] = reason
        return planner.PlannedItem(place_name="Goa State Museum", category="attraction", estimated_cost=50)

    monkeypatch.setattr(planner, "suggest_replacement", fake)
    r = client.post("/itinerary/{}/rain-swap".format(trip.id), headers=auth.headers, json={"day_number": 1})
    assert r.status_code == 200, r.text
    assert r.json()["swapped"] == [{"old_place": "Baga Beach", "new_place": "Goa State Museum", "estimated_cost": 50}]
    assert "INDOOR" in seen["reason"]
    day1 = r.json()["days"][0]["items"]
    assert "Goa State Museum" in [i["place_name"] for i in day1] and "Fish Curry Rice" in [i["place_name"] for i in day1]


# --- tips & story ---------------------------------------------------------------------------------

def test_tips_are_generated_once_and_carry_fixed_emergency_numbers(client, auth, trip, monkeypatch):
    calls = []

    def fake_tips(db, t, force=False):
        if t.tips and not force:
            return dict(t.tips, emergency=insights.EMERGENCY)
        calls.append(1)
        t.tips = {"summary": "Sunny and lovely.", "scams": [], "fair_prices": [], "etiquette": [], "safety": [], "must_eat": [], "pack": []}
        db.flush()
        return dict(t.tips, emergency=insights.EMERGENCY)

    monkeypatch.setattr(insights, "tips", fake_tips)
    a = client.get("/trips/{}/tips".format(trip.id), headers=auth.headers).json()
    b = client.get("/trips/{}/tips".format(trip.id), headers=auth.headers).json()
    assert a == b and len(calls) == 1
    assert {"name": "All emergencies", "number": "112"} in a["emergency"]


# --- multi-city -----------------------------------------------------------------------------------

def test_merge_slots_turns_several_places_into_an_ordered_route():
    slots, changed, _ = conversation.merge_slots({}, E(destination="Jaipur → Udaipur", cities=["Jaipur", "Udaipur"], origin="Delhi"))
    assert slots["cities"] == ["Jaipur", "Udaipur"] and slots["destination"] == "Jaipur → Udaipur"
    assert slots["origin"] == "Delhi" and "origin" in changed
    slots, _, _ = conversation.merge_slots(slots, E(destination="Goa"))
    assert "cities" not in slots and slots["destination"] == "Goa"


def _city_plan(cities_by_day):
    return planner.ItineraryPlan(days=[
        planner.PlannedDay(day_number=n, city=c, items=[
            planner.PlannedItem(place_name="Sight {}".format(n), category="attraction", estimated_cost=100),
        ])
        for n, c in enumerate(cities_by_day, start=1)
    ])


def test_validate_cities_checks_order_and_coverage():
    cities = ["Jaipur", "Udaipur"]
    assert planner.validate_cities(_city_plan(["Jaipur", "Jaipur", "Udaipur"]), cities) == []
    assert planner.validate_cities(_city_plan(["Udaipur", "Jaipur"]), cities)
    assert planner.validate_cities(_city_plan(["Jaipur", "Jaipur"]), cities)
    assert planner.validate_cities(_city_plan(["Jaipur", "Mumbai"]), cities)


def test_multi_city_plan_saves_each_days_city(client, auth, fake_llm, db):
    sid = str(uuid.uuid4())
    fake_llm.plan = _city_plan(["Jaipur", "Udaipur"])
    fake_llm.extractions = [
        E(destination="Jaipur → Udaipur", cities=["Jaipur", "Udaipur"], budget_total=20000, days_count=2,
          dates_undecided=True, preferences=["culture"]),
        E(is_confirmation=True),
    ]
    client.post("/chat", headers=auth.headers, json={"session_id": sid, "message": "Jaipur then Udaipur, 2 days, 20k"})
    r = client.post("/chat", headers=auth.headers, json={"session_id": sid, "message": "yes"}).json()
    assert fake_llm.last_slots["cities"] == ["Jaipur", "Udaipur"]
    trip = db.get(Trip, uuid.UUID(r["trip_id"]))
    assert trip.cities == ["Jaipur", "Udaipur"]
    cities = [d.city for d in db.query(Day).filter(Day.trip_id == trip.id).order_by(Day.day_number)]
    assert cities == ["Jaipur", "Udaipur"]


def test_other_users_cannot_use_these_endpoints(client, trip):
    other, _ = register(client)
    for method, path in [("get", "/trips/{}/split"), ("post", "/trips/{}/share"), ("get", "/itinerary/{}/rain-risk"),
                         ("get", "/trips/{}/getting-there")]:
        assert getattr(client, method)(path.format(trip.id), headers=other).status_code == 404
