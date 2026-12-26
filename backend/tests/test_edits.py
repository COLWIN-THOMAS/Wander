"""No repeated places, must-sees, and the swap / add / remove edits the traveller can make any time."""
import uuid

import pytest

from app.models.trip import Trip
from app.services import edits, google_places, planner
from app.services.itinerary_view import load_days
from tests.conftest import sample_plan


@pytest.fixture()
def owned(db, trip):
    return db.get(Trip, uuid.UUID(trip.id))


def names(db, trip):
    return [i["place_name"] for d in load_days(db, trip.id) for i in d["items"]]


def fake_pick(name, cost=0, category="attraction"):
    seen = {}

    def pick(dest, cat, max_cost, avoid, reason=None, **kw):
        seen.update(dest=dest, category=cat, max_cost=max_cost, avoid=list(avoid), reason=reason)
        return planner.PlannedItem(place_name=name, category=category, estimated_cost=cost, notes="Lovely at sunset")

    return pick, seen


class TestPlaceKey:
    def test_spelling_variations_are_the_same_place(self):
        assert planner.place_key("Hawa Mahal, Jaipur") == planner.place_key("The Hawa Mahal") == "hawa mahal"
        assert planner.place_key("Amber Fort") == planner.place_key("Amer Fort")
        assert planner.place_key("Hawa Mahal Jaipur", "Jaipur") == "hawa mahal"

    def test_different_places_stay_different(self):
        assert planner.place_key("City Palace") != planner.place_key("Jal Mahal")


class TestNoRepeats:
    def test_near_duplicate_across_days_is_flagged(self):
        plan = sample_plan(2)
        plan.days[1].items[1].place_name = "The Baga Beach, Goa"
        problems = planner.validate_plan(plan, 2, 100000)
        assert any("more than once" in p for p in problems)

    def test_same_restaurant_twice_in_one_day_is_flagged(self):
        plan = sample_plan(1)
        plan.days[0].items.append(planner.PlannedItem(place_name="Fish Curry Rice", category="restaurant", estimated_cost=200))
        assert any("more than once" in p for p in planner.validate_plan(plan, 1, 100000))

    def test_avoid_list_is_enforced(self):
        problems = planner.validate_plan(sample_plan(1), 1, 100000, avoid=["baga beach"])
        assert any("do_not_include" in p and "Baga Beach" in p for p in problems)

    def test_create_plan_passes_avoid_to_the_prompt_and_retries(self, monkeypatch):
        monkeypatch.setattr(planner, "gather_candidates", lambda *a, **k: ("(none)", {}, {}))
        calls = []

        def request(slots, candidates, feedback, avoid=None):
            calls.append((feedback, avoid))
            plan = sample_plan(1)
            if len(calls) == 1:
                return plan  # still has Baga Beach
            plan.days[0].items[1].place_name = "Candolim Beach"
            return plan

        monkeypatch.setattr(planner, "_request_plan", request)
        plan = planner.create_plan({"destination": "Goa", "budget_total": 10000, "days_count": 1}, avoid=["Baga Beach"])
        assert calls[0][1] == ["Baga Beach"] and "do_not_include" in calls[1][0]
        assert plan.days[0].items[1].place_name == "Candolim Beach"

    def test_rebuild_avoids_places_the_traveller_skipped(self, db, owned, monkeypatch):
        seen = {}
        owned.skipped_places = ["Calangute Beach"]

        def spy(slots, attempts=2, avoid=None):
            seen["avoid"] = avoid
            return sample_plan(slots["days_count"])

        monkeypatch.setattr(planner, "create_plan", spy)
        from app.services import replan

        replan.apply_changes(db, owned, instructions="more beaches")
        assert seen["avoid"] == ["Calangute Beach"]

    def test_partial_rebuild_avoids_places_on_kept_days(self, db, owned):
        avoid = planner.trip_avoid(db, owned, before_day=2)
        assert "Baga Beach" in avoid and "Fish Curry Rice" in avoid
        assert "Anjuna Beach 2" not in avoid and not any("Hotel" in a or "Taxi" in a for a in avoid)


class TestMustSees:
    def test_famous_temples_and_churches_are_always_candidates(self, monkeypatch):
        def search(dest, category, query_term=None):
            if query_term == planner.MUST_SEE_TERM:
                return [{"id": "w1", "displayName": {"text": "Bom Jesus Basilica"}, "rating": 3.9}]
            return [{"id": "p%d" % i, "displayName": {"text": "Spot %d" % i}, "rating": 4.8} for i in range(30)]

        monkeypatch.setattr(google_places, "search_places", search)
        text, _, _ = planner.gather_candidates("Goa", per_category=10)
        assert "Bom Jesus Basilica" in text and "famous must-see" in text


class TestEdits:
    def test_swap_remembers_the_old_place(self, db, owned, monkeypatch):
        pick, seen = fake_pick("Candolim Beach")
        monkeypatch.setattr(planner, "suggest_replacement", pick)
        item = next(i for i in owned_items(db, owned) if i.place_name == "Baga Beach")
        out = edits.swap_item(db, owned, item, reason="too crowded")
        assert out["new_place"] == "Candolim Beach" and owned.skipped_places == ["Baga Beach"]
        assert "Fish Curry Rice" in seen["avoid"] and "Anjuna Beach 2" in seen["avoid"]

    def test_hotel_and_visited_stops_cannot_be_swapped(self, db, owned):
        items = owned_items(db, owned)
        with pytest.raises(edits.EditError):
            edits.swap_item(db, owned, next(i for i in items if i.category == "hotel"))
        visited = next(i for i in items if i.place_name == "Baga Beach")
        visited.visited = True
        with pytest.raises(edits.EditError, match="already been"):
            edits.swap_item(db, owned, visited)

    def test_add_a_church_to_a_day(self, db, owned, monkeypatch):
        pick, seen = fake_pick("Se Cathedral")
        monkeypatch.setattr(planner, "suggest_replacement", pick)
        out = edits.add_item(db, owned, 2, "a famous church", time_slot="morning")
        assert out["added"] == "Se Cathedral" and out["time_slot"] == "morning"
        assert "famous church" in seen["reason"] and seen["max_cost"] <= edits.MAX_ADDED_COST
        assert "Se Cathedral" in names(db, owned)

    def test_remove_drops_one_stop_and_remembers_it(self, db, owned):
        item = next(i for i in owned_items(db, owned) if i.place_name == "Anjuna Beach 2")
        edits.remove_item(db, owned, item)
        assert "Anjuna Beach 2" not in names(db, owned) and "Baga Beach" in names(db, owned)
        assert owned.skipped_places == ["Anjuna Beach 2"]


class TestEditEndpoints:
    def test_swap_add_remove_over_http(self, client, auth, trip, db, monkeypatch):
        pick, _ = fake_pick("Candolim Beach")
        monkeypatch.setattr(planner, "suggest_replacement", pick)
        owned = db.get(Trip, uuid.UUID(trip.id))
        baga = next(i for i in owned_items(db, owned) if i.place_name == "Baga Beach")

        r = client.post("/itinerary/{}/items/{}/swap".format(trip.id, baga.id), headers=auth.headers, json={})
        assert r.status_code == 200, r.text
        assert r.json()["new_place"] == "Candolim Beach"

        pick2, _ = fake_pick("Basilica of Bom Jesus")
        monkeypatch.setattr(planner, "suggest_replacement", pick2)
        r = client.post("/itinerary/{}/days/1/add".format(trip.id), headers=auth.headers, json={"wish": "a famous church"})
        assert r.status_code == 200 and r.json()["added"] == "Basilica of Bom Jesus"

        r = client.delete("/itinerary/{}/items/{}".format(trip.id, baga.id), headers=auth.headers)
        assert r.status_code == 200
        assert "Candolim Beach" not in [i["place_name"] for d in r.json()["days"] for i in d["items"]]

    def test_someone_elses_stop_is_not_found(self, client, auth, trip, db):
        from tests.conftest import register

        other, _ = register(client)
        item = owned_items(db, db.get(Trip, uuid.UUID(trip.id)))[0]
        r = client.post("/itinerary/{}/items/{}/swap".format(trip.id, item.id), headers=other, json={})
        assert r.status_code == 404


def owned_items(db, trip):
    from app.models.day import Day
    from app.models.itinerary_item import ItineraryItem

    return db.query(ItineraryItem).join(Day, ItineraryItem.day_id == Day.id).filter(Day.trip_id == trip.id).all()


class TestTidyName:
    def test_shouting_names_and_city_tags_are_cleaned(self):
        assert planner.tidy_name("THIKANA MANDIR SRI GOVINDDEVJI , JAIPUR", "Jaipur") == "Thikana Mandir Sri Govinddevji"
        assert planner.tidy_name("Birla Mandir, Jaipur", "Jaipur") == "Birla Mandir"

    def test_normal_names_are_left_alone(self):
        assert planner.tidy_name("ITC Rajputana", "Jaipur") == "ITC Rajputana"
        assert planner.tidy_name("Café Palladio, Bani Park", "Jaipur") == "Café Palladio, Bani Park"
