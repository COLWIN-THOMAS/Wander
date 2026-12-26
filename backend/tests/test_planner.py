import pytest

from app.services import planner
from tests.conftest import sample_plan

SLOTS = {"destination": "Goa", "budget_total": 15000.0, "days_count": 2, "preferences": ["food"]}


def test_validate_plan_accepts_good_plan():
    assert planner.validate_plan(sample_plan(2), 2, 15000) == []


def test_validate_plan_flags_budget_day_count_and_negative_cost():
    plan = sample_plan(2)
    assert any("exceeds" in p for p in planner.validate_plan(plan, 2, 1000))
    assert any("exactly days" in p for p in planner.validate_plan(plan, 3, 15000))
    plan.days[0].items[0].estimated_cost = -1
    assert any("negative" in p for p in planner.validate_plan(plan, 2, 15000))


def test_validate_plan_flags_a_restaurant_or_attraction_repeated_across_days():
    plan = sample_plan(2)
    plan.days[1].items[1].place_name = plan.days[0].items[1].place_name  # same attraction both days
    assert any("more than once" in p.lower() for p in planner.validate_plan(plan, 2, 15000))


def test_validate_plan_allows_the_hotel_and_transport_to_repeat():
    plan = sample_plan(2)
    plan.days[1].items[0].place_name = plan.days[0].items[0].place_name  # same hotel both nights - fine
    # "Local Taxi" (transport) is already identical on both days by construction - also fine
    assert planner.validate_plan(plan, 2, 15000) == []


def test_validate_plan_flags_a_day_with_no_attractions():
    plan = sample_plan(2)
    del plan.days[0].items[1]  # remove day 1's only attraction, leaving just hotel/restaurant/transport
    problems = planner.validate_plan(plan, 2, 15000)
    assert any("no attraction" in p.lower() and "1" in p for p in problems)


def test_validate_plan_passes_when_every_day_has_at_least_one_attraction():
    assert planner.validate_plan(sample_plan(3), 3, 20000) == []


def test_create_plan_retries_once_with_feedback(monkeypatch):
    calls = []
    too_expensive = sample_plan(2)
    too_expensive.days[0].items[0].estimated_cost = 99999

    def fake_request(slots, candidates, feedback, avoid=None):
        calls.append(feedback)
        return too_expensive if len(calls) == 1 else sample_plan(2)

    monkeypatch.setattr(planner, "_request_plan", fake_request)
    monkeypatch.setattr(planner, "gather_candidates", lambda *a: ("", {}, {}))
    plan = planner.create_plan(SLOTS)
    assert calls[0] is None and "exceeds" in calls[1]
    assert planner.plan_total(plan) <= 15000


def test_create_plan_gives_up_after_retries(monkeypatch):
    bad = sample_plan(2)
    bad.days[0].items[0].estimated_cost = 99999
    monkeypatch.setattr(planner, "_request_plan", lambda *a: bad)
    monkeypatch.setattr(planner, "gather_candidates", lambda *a: ("", {}, {}))
    with pytest.raises(planner.PlanError):
        planner.create_plan(SLOTS)


def test_save_plan_replaces_existing_itinerary(client, db, auth, trip):
    from app.models.trip import Trip
    import uuid
    t = db.get(Trip, uuid.UUID(trip.id))
    planner.save_plan(db, t, sample_plan(3))
    db.flush()
    days = client.get("/itinerary/" + trip.id, headers=auth.headers).json()["days"]
    assert [d["day_number"] for d in days] == [1, 2, 3]


def test_gather_candidates_survives_places_outage(monkeypatch):
    from app.services import google_places

    def boom(dest, cat, query_term=None):
        raise google_places.PlacesError("down")

    monkeypatch.setattr(google_places, "search_places", boom)
    text, coords, hotel_prices = planner.gather_candidates("Goa")
    assert "no candidate list" in text
    assert coords == {} and hotel_prices == {}


class TestAttractionCandidates:
    """The generic "tourist attractions in X" search never reflects a stated interest like
    "adventure" - these cover the fix: a real search for the preference tag itself, merged with
    the generic results."""

    def _fake_search(self, by_query_term):
        def fake(dest, cat, query_term=None):
            return by_query_term.get(query_term, [])
        return fake

    def test_merges_generic_and_preference_driven_results(self, monkeypatch):
        from app.services import google_places

        generic = [{"id": "g1", "displayName": {"text": "Scenic Viewpoint"}, "rating": 4.5}]
        adventure = [{"id": "a1", "displayName": {"text": "Paragliding Goa"}, "rating": 4.8}]
        monkeypatch.setattr(google_places, "search_places", self._fake_search({None: generic, "adventure": adventure}))

        places = planner._attraction_candidates("Goa", ["adventure"])
        names = {p["displayName"]["text"] for p in places}
        assert names == {"Scenic Viewpoint", "Paragliding Goa"}

    def test_dedupes_by_place_id_across_searches(self, monkeypatch):
        from app.services import google_places

        shared = {"id": "x1", "displayName": {"text": "Shared Place"}, "rating": 4.0}
        monkeypatch.setattr(google_places, "search_places", self._fake_search({None: [shared], "nature": [shared]}))

        places = planner._attraction_candidates("Goa", ["nature"])
        assert len(places) == 1

    def test_caps_extra_searches_at_two_preference_tags(self, monkeypatch):
        from app.services import google_places

        calls = []

        def fake(dest, cat, query_term=None):
            calls.append(query_term)
            return []

        monkeypatch.setattr(google_places, "search_places", fake)
        planner._attraction_candidates("Goa", ["adventure", "nightlife", "wellness"])
        # the searches run at the same time, so only the set is fixed; the third preference is never searched
        assert sorted(calls, key=str) == sorted([None, planner.MUST_SEE_TERM, "adventure", "nightlife"], key=str)

    def test_a_single_failed_preference_search_does_not_lose_the_others(self, monkeypatch):
        from app.services import google_places

        good = [{"id": "a1", "displayName": {"text": "Paragliding Goa"}, "rating": 4.8}]

        def fake(dest, cat, query_term=None):
            if query_term == "nightlife":
                raise google_places.PlacesError("down")
            return good if query_term == "adventure" else []

        monkeypatch.setattr(google_places, "search_places", fake)
        places = planner._attraction_candidates("Goa", ["adventure", "nightlife"])
        assert {p["id"] for p in places} == {"a1"}


def test_gather_candidates_feeds_preferences_into_the_attraction_search(monkeypatch):
    from app.services import google_places

    captured = {}

    def fake(dest, cat, query_term=None):
        if cat == "attraction":
            captured.setdefault("query_terms", []).append(query_term)
        return []

    monkeypatch.setattr(google_places, "search_places", fake)
    planner.gather_candidates("Goa", preferences=["adventure"])
    assert "adventure" in captured["query_terms"]


def test_regenerate_endpoint(client, auth, trip, monkeypatch):
    monkeypatch.setattr(planner, "create_plan", lambda slots, attempts=2, **kw: sample_plan(slots["days_count"]))
    r = client.post(f"/itinerary/{trip.id}/regenerate", headers=auth.headers,
                    json={"changes": {"days_count": 3, "budget_total": 20000}})
    assert r.status_code == 200 and len(r.json()["days"]) == 3
    t = client.get("/trips/" + trip.id, headers=auth.headers).json()
    assert t["days_count"] == 3 and t["budget_total"] == 20000


def test_regenerate_reports_infeasible_budget(client, auth, trip, monkeypatch):
    def boom(slots, attempts=2, **kw):
        raise planner.PlanError("too tight")

    monkeypatch.setattr(planner, "create_plan", boom)
    r = client.post(f"/itinerary/{trip.id}/regenerate", headers=auth.headers, json={"changes": {"budget_total": 10}})
    assert r.status_code == 422
    assert len(client.get("/itinerary/" + trip.id, headers=auth.headers).json()["days"]) == 2  # untouched


class TestHotelPriceOverride:
    def test_overrides_matching_hotel_cost(self):
        plan = sample_plan(1)
        plan.days[0].items[0].place_name = "Hotel Stay 1"
        planner._apply_hotel_price_overrides(plan, {"hotel stay 1": 5000.0})
        assert plan.days[0].items[0].estimated_cost == 5000.0

    def test_leaves_unmatched_or_non_hotel_items_alone(self):
        plan = sample_plan(1)
        original_restaurant_cost = plan.days[0].items[2].estimated_cost
        planner._apply_hotel_price_overrides(plan, {"some other hotel": 5000.0})
        assert plan.days[0].items[0].estimated_cost != 5000.0
        assert plan.days[0].items[2].estimated_cost == original_restaurant_cost


class TestRouteReordering:
    def test_leaves_day_untouched_with_fewer_than_three_located_items(self):
        plan = sample_plan(1)
        items = plan.days[0].items
        result = planner._reorder_day_items(items, {"baga beach": (15.55, 73.75)})
        assert result == items

    def test_reorders_attractions_but_pins_restaurants_and_transport(self):
        day = sample_plan(1).days[0]
        day.items.insert(2, planner.PlannedItem(place_name="Fort Aguada", category="attraction", estimated_cost=0))
        items = day.items  # Hotel Stay 1, Baga Beach, Fort Aguada, Fish Curry Rice, Local Taxi
        coords = {
            "hotel stay 1": (15.50, 73.80),
            "baga beach": (15.60, 73.95),  # far from the hotel
            "fort aguada": (15.49, 73.77),  # close to the hotel - should be visited first despite being listed second
        }
        result = planner._reorder_day_items(items, coords)
        # the two attractions get reordered by real distance...
        assert [i.place_name for i in result[:3]] == ["Hotel Stay 1", "Fort Aguada", "Baga Beach"]
        # ...but the restaurant (breakfast/lunch/dinner chronology) and transport never move -
        # geographic reordering must never scramble meal order.
        assert result[3].place_name == "Fish Curry Rice"
        assert result[4].place_name == "Local Taxi"
        assert {i.place_name for i in result} == {i.place_name for i in items}  # no item lost or duplicated

    def test_a_single_extra_attraction_is_not_enough_to_trigger_reordering(self):
        # Restaurants no longer count toward the "at least 3 locatable items" threshold, so a day
        # with only the hotel + one attraction (2 locatable items) is correctly left untouched.
        items = sample_plan(1).days[0].items
        coords = {"hotel stay 1": (15.50, 73.80), "baga beach": (15.55, 73.75), "fish curry rice": (15.52, 73.90)}
        assert planner._reorder_day_items(items, coords) == items

    def test_apply_route_optimization_updates_every_day(self):
        plan = sample_plan(2)
        coords = {
            "hotel stay 1": (15.50, 73.80),
            "hotel stay 2": (15.50, 73.80),
            "baga beach": (15.55, 73.75),
            "fish curry rice": (15.52, 73.90),
        }
        planner._apply_route_optimization(plan, coords)
        for day in plan.days:
            assert day.items[0].category == "hotel"


class TestSuggestReplacement:
    def _mock(self, monkeypatch, item, coords=None, hotel_prices=None):
        monkeypatch.setattr(planner, "_request_replacement", lambda *a: item)
        monkeypatch.setattr(planner, "gather_candidates", lambda d: ("", coords or {}, hotel_prices or {}))

    def test_returns_a_valid_replacement(self, monkeypatch):
        self._mock(monkeypatch, planner.PlannedItem(place_name="New Beach", category="attraction", estimated_cost=0))
        item = planner.suggest_replacement("Goa", "attraction", max_cost=500, avoid=["Baga Beach"])
        assert item.place_name == "New Beach"

    def test_forces_the_slot_category_regardless_of_llm_output(self, monkeypatch):
        self._mock(monkeypatch, planner.PlannedItem(place_name="New Beach", category="restaurant", estimated_cost=0))
        item = planner.suggest_replacement("Goa", "attraction", max_cost=500, avoid=[])
        assert item.category == "attraction"

    def test_rejects_a_replacement_over_the_cost_cap(self, monkeypatch):
        self._mock(monkeypatch, planner.PlannedItem(place_name="Fancy Place", category="restaurant", estimated_cost=9999))
        with pytest.raises(planner.ReplacementError):
            planner.suggest_replacement("Goa", "restaurant", max_cost=500, avoid=[])

    def test_rejects_a_replacement_already_in_the_avoid_list(self, monkeypatch):
        self._mock(monkeypatch, planner.PlannedItem(place_name="Baga Beach", category="attraction", estimated_cost=0))
        with pytest.raises(planner.ReplacementError):
            planner.suggest_replacement("Goa", "attraction", max_cost=500, avoid=["Baga Beach"])

    def test_grounds_a_hotel_replacement_in_the_ml_price_when_within_budget(self, monkeypatch):
        self._mock(
            monkeypatch,
            planner.PlannedItem(place_name="New Hotel", category="hotel", estimated_cost=3000),
            hotel_prices={"new hotel": 2500.0},
        )
        item = planner.suggest_replacement("Delhi", "hotel", max_cost=4000, avoid=[])
        assert item.estimated_cost == 2500.0

    def test_keeps_llm_cost_if_ml_price_would_exceed_the_cap(self, monkeypatch):
        self._mock(
            monkeypatch,
            planner.PlannedItem(place_name="New Hotel", category="hotel", estimated_cost=3000),
            hotel_prices={"new hotel": 9000.0},
        )
        item = planner.suggest_replacement("Delhi", "hotel", max_cost=4000, avoid=[])
        assert item.estimated_cost == 3000


def test_create_plan_grounds_hotel_price_and_reorders_stops(monkeypatch):
    plan = sample_plan(2)
    plan.days[0].items[0].place_name = "Hotel Stay 1"
    monkeypatch.setattr(planner, "_request_plan", lambda *a: plan)
    monkeypatch.setattr(
        planner,
        "gather_candidates",
        lambda *a: (
            "",
            {"hotel stay 1": (15.50, 73.80), "baga beach": (15.55, 73.75), "fish curry rice": (15.52, 73.90)},
            {"hotel stay 1": 6000.0},
        ),
    )
    result = planner.create_plan(SLOTS)
    assert result.days[0].items[0].place_name == "Hotel Stay 1"
    assert result.days[0].items[0].estimated_cost == 6000.0
