"""'Price wrong?' reports feed later plans: blended, per unit, same area only."""
import pytest

from app.services import planner, reported_prices
from app.services.planner import ItineraryPlan, PlannedDay, PlannedItem


def row(user, place, cat, paid, estimate, area="Jaipur", travellers=2, place_id=None):
    unit = reported_prices._unit
    return {"user": user, "key": planner.place_key(place), "place_id": place_id, "area": reported_prices._words(area),
            "category": cat, "paid": unit(cat, paid, travellers), "estimate": unit(cat, estimate, travellers)}


@pytest.fixture()
def reports(monkeypatch):
    rows = []
    monkeypatch.setattr(reported_prices, "_rows", lambda: rows)
    return rows


def test_one_report_moves_the_price_halfway(reports):
    reports.append(row("a", "Pearl Palace Hotel", "hotel", 3000, 2000))  # 2 travellers = 1 room
    assert reported_prices.unit_price("Pearl Palace Hotel", "hotel", "Jaipur") == 2500


def test_more_people_agreeing_move_it_further_and_each_person_counts_once(reports):
    reports.append(row("a", "Laxmi Mishthan Bhandar", "restaurant", 1200, 600))  # 600/300 per person
    reports.append(row("a", "Laxmi Mishthan Bhandar", "restaurant", 4000, 600))  # same person again: only the latest counts
    reports.append(row("b", "Laxmi Mishthan Bhandar", "restaurant", 1000, 600))
    reports.append(row("c", "Laxmi Mishthan Bhandar", "restaurant", 1000, 600))
    # per person: paid 2000, 500, 500 -> median 500; estimate 300; n=3 -> 0.75*500 + 0.25*300
    assert reported_prices.unit_price("Laxmi Mishthan Bhandar", "restaurant", "Jaipur") == 450


def test_reports_only_count_in_the_same_area(reports):
    reports.append(row("a", "Hotel Sunshine", "hotel", 5000, 2000, area="Goa"))
    assert reported_prices.unit_price("Hotel Sunshine", "hotel", "Jaipur") is None
    assert reported_prices.unit_price("Hotel Sunshine", "hotel", "North Goa") == 3500
    reports.append(row("b", "Another Name", "hotel", 4000, 2000, area="Goa", place_id="g1"))
    assert reported_prices.unit_price("Renamed On Google", "hotel", "Somewhere", place_id="g1") == 3000


def test_a_new_plan_uses_what_travellers_paid(reports):
    reports.append(row("a", "Amber Fort", "attraction", 1000, 400))  # 2 people: 500 vs 200 each -> 350
    plan = ItineraryPlan(days=[PlannedDay(day_number=1, city="Jaipur", items=[
        PlannedItem(place_name="Amer Fort", category="attraction", estimated_cost=400),
        PlannedItem(place_name="Auto to Amer", category="transport", estimated_cost=400)])])
    changed = reported_prices.apply(plan, {"destination": "Jaipur", "travellers": 2})
    assert plan.days[0].items[0].estimated_cost == 700 and changed[0]["from"] == 400
    assert plan.days[0].items[1].estimated_cost == 400  # fares aren't learned


def test_reporting_a_price_records_the_place_and_is_used(client, auth, db, trip):
    reported_prices.forget()
    t = client.get("/trips/{}".format(trip.id), headers=auth.headers).json()
    stop = next(i for i in t["days"][0]["items"] if i["category"] == "restaurant")
    r = client.post("/itinerary/{}/items/{}/price-report".format(trip.id, stop["id"]), headers=auth.headers, json={"actual": 600})
    assert r.status_code == 202
    rows = reported_prices._load(db)
    assert rows and rows[-1]["key"] == planner.place_key(stop["place_name"]) and rows[-1]["paid"] == 600
