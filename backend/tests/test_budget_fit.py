"""Low budgets: plans that fit them (hostels, street food, buses), trimming instead of failing, and an
honest answer - without a paid planner call - when a budget is below what any trip costs."""
import uuid

import pytest

from app.services import hotel_prices, llm, planner
from tests.conftest import sample_plan

JAIPUR = {"destination": "Jaipur", "budget_total": 10000.0, "days_count": 3, "preferences": ["sightseeing"]}


def place(name, rating=4.2):
    return {"id": name, "displayName": {"text": name}, "rating": rating, "location": {"latitude": 26.9, "longitude": 75.8}}


class TestStyle:
    def test_styles_follow_money_per_person_per_day(self):
        assert planner.budget_style({**JAIPUR, "budget_total": 4000}) == "shoestring"
        assert planner.budget_style(JAIPUR) == "value"  # ~3,333 a day
        assert planner.budget_style({**JAIPUR, "budget_total": 30000}) == "comfort"
        assert planner.budget_style({**JAIPUR, "budget_total": 20000, "travellers": 4}) == "shoestring"

    def test_minimum_is_hostels_street_food_and_buses(self):
        assert planner.minimum_budget(JAIPUR) == 2500  # 2 nights + 3 days at Rs 450, rounded up
        assert planner.minimum_budget({**JAIPUR, "travellers": 2}) == 4500

    def test_the_planner_is_told_how_to_spend(self, monkeypatch):
        seen = {}

        def grab(client, params):
            seen.update(system=params["system"], user=params["messages"][0]["content"])
            return sample_plan(3)

        monkeypatch.setattr(planner, "_stream_plan", grab)
        monkeypatch.setattr(planner, "_planner_client", lambda *a: object())
        planner._request_plan({**JAIPUR, "budget_total": 5000}, "", None)
        assert "SHOESTRING" in seen["system"] and "hostel" in seen["system"] and "Use the money" not in seen["system"]
        assert '"budget_style": "shoestring"' in seen["user"]
        planner._request_plan({**JAIPUR, "budget_total": 60000}, "", None)
        assert "Use the money" in seen["system"]


class TestStays:
    def test_low_budgets_never_get_padded_with_expensive_hotels(self, monkeypatch):
        rates = {"rambagh palace": 45000, "zostel jaipur": 700, "moustache hostel": 650, "hotel pearl palace": 2600, "mid inn": 5000}
        terms = []

        def search(dest, cat, term=None):
            terms.append(term)
            return [place(n.title()) for n in rates]

        monkeypatch.setattr(planner, "_search", search)
        monkeypatch.setattr(hotel_prices, "estimate", lambda dest, pool, season=None: dict(rates))
        cap = planner.nightly_cap(JAIPUR)  # 10,000 * 45% / 2 nights = 2,250
        found, _ = planner._hotel_candidates("Jaipur", 15, cap)
        names = [p["displayName"]["text"].lower() for p in found]
        assert "hostels" in terms
        assert {"moustache hostel", "zostel jaipur"} <= set(names)
        assert "rambagh palace" not in names and "mid inn" not in names
        assert all(rates[n] <= cap * 1.25 for n in names)

    def test_when_no_stay_fits_the_planner_is_told_to_find_a_cheap_one(self, monkeypatch):
        monkeypatch.setattr(planner, "_search", lambda dest, cat, term=None: [place("Rambagh Palace")] if cat == "hotel" else [])
        monkeypatch.setattr(planner, "_attraction_candidates", lambda d, p: [])
        monkeypatch.setattr(hotel_prices, "estimate", lambda dest, pool, season=None: {"rambagh palace": 45000})
        text, _, prices = planner.gather_candidates("Jaipur", 10, [], 2250)
        assert "none of the stays found fit" in text and "Rambagh" not in text and prices == {}


def over_budget_plan():
    plan = sample_plan(3)
    for d in plan.days:
        for i in d.items:
            if i.category == "hotel":
                i.place_name, i.estimated_cost = "Fancy Haveli", 6000
    # a pricey extra on day 1 beside the free beach
    plan.days[0].items.insert(2, planner.PlannedItem(place_name="Hot Air Balloon Ride", category="attraction", estimated_cost=4000))
    return plan


class TestTrimming:
    def test_moves_to_the_cheapest_priced_stay_then_drops_pricey_extras(self):
        plan = over_budget_plan()
        planner._hotel_display["zostel jaipur"] = "Zostel Jaipur"
        planner.fit_to_budget(plan, 10000, {"zostel jaipur": 700.0, "hotel pearl palace": 2600.0}, rooms=1)
        hotels = {(i.place_name, i.estimated_cost) for d in plan.days for i in d.items if i.category == "hotel"}
        assert hotels == {("Zostel Jaipur", 700.0)}
        assert planner.plan_total(plan) <= 10000
        assert all(any(i.category == "attraction" for i in d.items) for d in plan.days)  # every day keeps a sight

    def test_never_removes_a_days_only_sight(self):
        plan = sample_plan(2)
        plan.days[0].items[1].estimated_cost = 50000  # the only attraction on day 1
        planner.fit_to_budget(plan, 5000, {}, rooms=1)
        assert any(i.category == "attraction" for i in plan.days[0].items)

    def test_last_attempt_is_trimmed_instead_of_failing(self, monkeypatch):
        monkeypatch.setattr(planner, "_request_plan", lambda *a: over_budget_plan())
        monkeypatch.setattr(planner, "gather_candidates", lambda *a: ("", {}, {"zostel jaipur": 700.0}))
        plan = planner.create_plan({**JAIPUR, "days_count": 3})
        assert planner.plan_total(plan) <= 10000

    def test_reports_the_cheapest_it_could_make(self, monkeypatch):
        monkeypatch.setattr(planner, "_request_plan", lambda *a: over_budget_plan())
        monkeypatch.setattr(planner, "gather_candidates", lambda *a: ("", {}, {}))
        with pytest.raises(planner.PlanError) as e:
            planner.create_plan({**JAIPUR, "budget_total": 6000})
        assert e.value.cheapest and e.value.cheapest > 6000
        assert "leanest plan" in planner.explain(e.value, 6000)


class TestConversation:
    def test_an_impossible_budget_is_answered_without_calling_the_planner(self, client, auth, fake_llm):
        r = client.post("/chat/quick", headers=auth.headers, json={
            "session_id": str(uuid.uuid4()), "destination": "Goa", "budget_total": 1500, "days_count": 3})
        assert r.status_code == 200, r.text
        reply = r.json()["reply_text"]
        assert "leanest trip" in reply and "2,500" in reply
        assert not getattr(fake_llm, "last_slots", None)  # no plan was requested

    def test_a_near_miss_offers_the_cheapest_total(self, client, auth, monkeypatch, fake_llm):
        def no_fit(slots, attempts=2, **kw):
            raise planner.PlanError("over", cheapest=7340)
        monkeypatch.setattr(planner, "create_plan", no_fit)
        r = client.post("/chat/quick", headers=auth.headers, json={
            "session_id": str(uuid.uuid4()), "destination": "Jaipur", "budget_total": 6000, "days_count": 3})
        reply = r.json()["reply_text"]
        assert "7,340" in reply and "7,500" in reply


class TestGettingAround:
    def test_a_lone_evening_taxi_moves_to_the_morning(self):
        plan = sample_plan(1)
        for i in plan.days[0].items:
            i.time_slot = {"hotel": "night", "transport": "evening", "restaurant": "night", "attraction": "afternoon"}[i.category]
        planner._place_transport(plan)
        assert next(i for i in plan.days[0].items if i.category == "transport").time_slot == "morning"

    def test_a_cab_beside_a_real_stop_stays_put(self):
        plan = sample_plan(1)
        for i in plan.days[0].items:
            i.time_slot = "afternoon" if i.category in ("transport", "attraction") else "night"
        planner._place_transport(plan)
        assert next(i for i in plan.days[0].items if i.category == "transport").time_slot == "afternoon"

    def test_prompt_asks_for_honest_transport_and_real_evenings(self):
        assert "Never put a transport item on its own in an evening" in planner.PLANNER_SYSTEM
        assert "Evenings are for experiences" in planner.PLANNER_SYSTEM


class TestUsesTheBudget:
    """₹15k should buy a ₹14k trip, not a ₹9k one."""

    def test_every_style_aims_at_about_95_percent(self):
        for budget in (4000, 10000, 60000):
            rule = planner.spend_rule({**JAIPUR, "budget_total": budget})
            assert "aim_to_spend_rupees" in rule and "95%" in rule

    def test_a_cheap_stay_is_upgraded_to_the_best_that_still_fits(self):
        plan = sample_plan(3)  # hotels 800 x 3 nights (one per day in the sample)
        planner._hotel_display.update({"haveli inn": "Haveli Inn", "palace suites": "Palace Suites"})
        before = planner.plan_total(plan)
        assert planner.use_budget(plan, 10000, {"haveli inn": 2400.0, "palace suites": 9000.0, "zostel": 700.0}, rooms=1)
        hotels = {i.place_name for d in plan.days for i in d.items if i.category == "hotel"}
        assert hotels == {"Haveli Inn"} and before < planner.plan_total(plan) <= 10000 * 0.98

    def test_an_underspent_plan_is_retried_with_feedback_then_accepted(self, monkeypatch):
        calls = []

        def request(slots, candidates, feedback, avoid=None):
            calls.append(feedback)
            return sample_plan(2)  # ~2,700 on a 15,000 budget, both times

        monkeypatch.setattr(planner, "_request_plan", request)
        monkeypatch.setattr(planner, "gather_candidates", lambda *a: ("", {}, {}))
        plan = planner.create_plan({"destination": "Goa", "budget_total": 15000.0, "days_count": 2, "preferences": []})
        assert calls[0] is None and "only" in calls[1] and "14250" in calls[1]
        assert len(calls) == 2 and plan  # never fails just for coming in low

    def test_the_free_top_up_avoids_a_paid_retry(self, monkeypatch):
        calls = []
        monkeypatch.setattr(planner, "_request_plan", lambda *a: calls.append(1) or sample_plan(2))
        planner._hotel_display["sea view"] = "Sea View"
        monkeypatch.setattr(planner, "gather_candidates", lambda *a: ("", {}, {"sea view": 6000.0}))
        plan = planner.create_plan({"destination": "Goa", "budget_total": 15000.0, "days_count": 2, "preferences": []})
        assert len(calls) == 1 and planner.plan_total(plan) >= 15000 * planner.UNDER


class TestNeverWorse:
    """The Jaipur ₹10k failure: a valid but low first plan, then a retry that slipped - keep the first."""

    def _cands(self):
        planner._candidate_info["jaipur"] = {"hours": {}, "restaurants": [
            {"name": "Laxmi Mishthan Bhandar", "periods": None, "rating": 4.4, "free": False},
            {"name": "Peacock Restaurant", "periods": None, "rating": 4.3, "free": False}],
            "sights": [{"name": "Johari Bazaar", "periods": None, "rating": 4.3, "free": True}]}

    def test_an_invalid_retry_falls_back_to_the_valid_first_plan(self, monkeypatch):
        low = sample_plan(2)  # valid, ~2,700 of 15,000
        broken = sample_plan(2)
        broken.days[0].items = [i for i in broken.days[0].items if i.category != "attraction"]  # and no spare to fix it
        plans = [low, broken]
        monkeypatch.setattr(planner, "_request_plan", lambda *a: plans.pop(0))
        monkeypatch.setattr(planner, "gather_candidates", lambda *a: ("", {}, {}))
        planner._candidate_info.pop("goa", None)
        plan = planner.create_plan({"destination": "Goa", "budget_total": 15000.0, "days_count": 2, "preferences": []})
        assert all(any(i.category == "attraction" for i in d.items) for d in plan.days)

    def test_a_repeated_restaurant_is_swapped_for_an_unused_candidate(self):
        self._cands()
        plan = sample_plan(2)
        plan.days[1].items[2].place_name = "Fish Curry Rice"  # day 1's restaurant again
        plan.days[1].items.insert(1, planner.PlannedItem(place_name="Laxmi Mishthan Bhandar", category="restaurant", estimated_cost=150))
        changes = planner.repair_plan(plan, {"destination": "Jaipur", "days_count": 2})
        names = [i.place_name for d in plan.days for i in d.items if i.category == "restaurant"]
        assert len(names) == len(set(names)) and "Peacock Restaurant" in names  # not Laxmi again: it's already in the plan
        assert changes and planner.validate_plan(plan, 2, 99999) == []

    def test_a_day_without_a_sight_gets_a_free_one(self):
        self._cands()
        plan = sample_plan(2)
        plan.days[1].items = [i for i in plan.days[1].items if i.category != "attraction"]
        planner.repair_plan(plan, {"destination": "Jaipur", "days_count": 2})
        added = [i for i in plan.days[1].items if i.category == "attraction"]
        assert [(i.place_name, i.estimated_cost) for i in added] == [("Johari Bazaar", 0)]


def test_odd_notes_are_dropped_but_good_ones_stay():
    plan = sample_plan(1)
    notes = ["One nicer meal of the trip, try the laal maas again if non-veg day", "Try the dal baati churma",
             "Same as day 1, go early", "Order the thali if you're vegetarian"]
    for i, n in zip(plan.days[0].items, notes):
        i.notes = n
    assert planner.tidy_notes(plan) == 3
    assert [i.notes for i in plan.days[0].items] == [None, "Try the dal baati churma", None, None]
