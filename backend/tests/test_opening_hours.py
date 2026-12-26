"""Every stop is planned for a time it's open (real Google hours), checked after the plan is written
and after the route reorder - no paid calls."""
import datetime

from app.services import opening_hours as oh
from app.services import planner
from app.services.planner import ItineraryPlan, PlannedDay, PlannedItem


def daily(open_h, close_h, closed_days=()):
    """Google-style periods: open every day open_h..close_h (hours may be fractional)."""
    def t(day, h):
        return {"day": day, "hour": int(h), "minute": int(round((h % 1) * 60))}
    return [{"open": t(d, open_h), "close": t(d, close_h)} for d in range(7) if d not in closed_days]


HOURS = {
    "amer fort": daily(8, 17.5),
    "albert hall museum": daily(9, 17, closed_days=(1,)),   # closed Mondays
    "jal mahal": [{"open": {"day": 0, "hour": 0, "minute": 0}}],  # 24h viewpoint
    "breakfast cafe": daily(7, 11),
    "dinner house": daily(12, 23),
}


def item(name, cat, slot, cost=100):
    return PlannedItem(place_name=name, category=cat, estimated_cost=cost, time_slot=slot)


def one_day(*items, n=1):
    return PlannedDay(day_number=n, items=list(items))


class TestHours:
    def test_overlap_and_summary(self):
        assert oh.fits(HOURS["amer fort"], "attraction", "afternoon", 3) is True
        assert oh.fits(HOURS["amer fort"], "attraction", "evening", 3) is False  # only 30 min after 5pm
        assert oh.fits(HOURS["jal mahal"], "attraction", "night", 3) is True
        assert oh.fits(None, "attraction", "night", 3) is None
        assert oh.summary(HOURS["albert hall museum"]) == "9:00-17:00, closed Mon"
        assert oh.summary(HOURS["jal mahal"]) == "open 24h"

    def test_a_fort_put_in_the_evening_moves_to_the_afternoon(self):
        plan = ItineraryPlan(days=[one_day(item("Breakfast Cafe", "restaurant", "morning"), item("Amber Fort", "attraction", "evening"),
                                           item("Dinner House", "restaurant", "night"))])
        oh.repair(plan, HOURS)
        assert next(i for i in plan.days[0].items if i.place_name == "Amber Fort").time_slot == "afternoon"

    def test_a_museum_closed_that_weekday_swaps_days(self):
        monday = datetime.date(2026, 12, 7)  # day 1 Monday, day 2 Tuesday
        plan = ItineraryPlan(days=[one_day(item("Albert Hall Museum", "attraction", "afternoon")),
                                   one_day(item("Jal Mahal", "attraction", "afternoon"), n=2)])
        oh.repair(plan, HOURS, monday)
        assert plan.days[0].items[0].place_name == "Jal Mahal" and plan.days[1].items[0].place_name == "Albert Hall Museum"

    def test_meals_swap_when_each_suits_the_other_slot(self):
        plan = ItineraryPlan(days=[one_day(item("Dinner House", "restaurant", "morning"), item("Breakfast Cafe", "restaurant", "night"))])
        oh.repair(plan, HOURS)
        slots = {i.place_name: i.time_slot for i in plan.days[0].items}
        assert slots == {"Breakfast Cafe": "morning", "Dinner House": "night"}

    def test_a_closed_dinner_spot_is_replaced_by_one_that_is_open(self):
        plan = ItineraryPlan(days=[one_day(item("Breakfast Cafe", "restaurant", "night", 400))])
        oh.repair(plan, HOURS, spare_restaurants=[{"name": "Late Kitchen", "periods": daily(18, 23.5), "rating": 4.5}])
        meal = plan.days[0].items[0]
        assert meal.place_name == "Late Kitchen" and meal.time_slot == "night" and meal.estimated_cost == 400

    def test_no_data_forts_and_museums_stay_in_daytime(self):
        plan = ItineraryPlan(days=[one_day(item("Nahargarh Fort", "attraction", "night"), item("Chokhi Dhani", "attraction", "night"))])
        oh.repair(plan, {})
        slots = {i.place_name: i.time_slot for i in plan.days[0].items}
        assert slots["Nahargarh Fort"] == "afternoon" and slots["Chokhi Dhani"] == "night"  # a night village show is fine

    def test_an_empty_evening_gets_a_free_spot_that_is_open(self):
        plan = ItineraryPlan(days=[one_day(item("Amber Fort", "attraction", "morning"), item("Dinner House", "restaurant", "night"))])
        oh.repair(plan, HOURS, spare_sights=[{"name": "Johari Bazaar", "periods": daily(10, 22), "free": True},
                                             {"name": "City Palace", "periods": daily(9, 17), "free": False}])
        evening = [i for i in plan.days[0].items if i.time_slot == "evening"]
        assert [(i.place_name, i.estimated_cost) for i in evening] == [("Johari Bazaar", 0)]

    def test_the_planner_runs_the_check_after_routing(self, monkeypatch):
        bad = planner.ItineraryPlan(days=[PlannedDay(day_number=d, items=[
            item("Hotel Stay {}".format(d), "hotel", "night", 800), item("Morning Cafe {}".format(d), "restaurant", "morning", 200),
            item("Old Fort {}".format(d), "attraction", "night", 100), item("Thali {}".format(d), "restaurant", "afternoon", 200)])
            for d in (1, 2)])
        monkeypatch.setattr(planner, "_request_plan", lambda *a: bad)
        monkeypatch.setattr(planner, "gather_candidates", lambda *a: ("", {}, {}))
        plan = planner.create_plan({"destination": "Jaipur", "budget_total": 8000, "days_count": 2, "preferences": []})
        assert all(i.time_slot not in ("evening", "night") for d in plan.days for i in d.items if "Fort" in i.place_name)

    def test_candidates_show_hours_to_the_planner(self, monkeypatch):
        fort = {"id": "f", "displayName": {"text": "Amber Fort"}, "rating": 4.6, "regularOpeningHours": {"periods": HOURS["amer fort"]}}
        monkeypatch.setattr(planner, "_search", lambda dest, cat, term=None: [fort] if cat == "attraction" else [])
        monkeypatch.setattr(planner, "_attraction_candidates", lambda d, p: [fort])
        text, _, _ = planner.gather_candidates("Jaipur", 10, [], None)
        assert "Amber Fort" in text and "hours 8:00-17:30" in text
        assert planner._candidate_info["jaipur"]["hours"]["amer fort"]


def test_a_sight_closing_at_nine_is_not_a_night_visit():
    assert oh.fits(daily(7, 21), "attraction", "night", 3) is False
    assert oh.fits(daily(7, 21), "attraction", "evening", 3) is True


def test_every_fix_is_recorded_as_a_list_and_saved_with_the_trip(client, auth, db, monkeypatch):
    import uuid
    from app.models.trip import Trip
    bad = planner.ItineraryPlan(days=[PlannedDay(day_number=d, items=[
        item("Hotel Stay {}".format(d), "hotel", "night", 800), item("Cafe {}".format(d), "restaurant", "morning", 200),
        item("Old Fort {}".format(d), "attraction", "night", 100), item("Thali {}".format(d), "restaurant", "afternoon", 200)])
        for d in (1, 2)])
    monkeypatch.setattr(planner, "_request_plan", lambda *a: bad)
    monkeypatch.setattr(planner, "gather_candidates", lambda *a: ("", {}, {}))
    plan = planner.create_plan({"destination": "Jaipur", "budget_total": 3000, "days_count": 2, "preferences": []})
    checks = plan._checks
    assert checks and all(set(c) == {"day", "place", "problem", "fix"} for c in checks)
    fort = next(c for c in checks if c["place"] == "Old Fort 1")
    assert "Not open in the night" in fort["problem"] and fort["fix"].startswith("Moved to")
    r = client.post("/trips", headers=auth.headers, json={"destination": "Jaipur", "budget_total": 3000, "days_count": 2})
    t = db.get(Trip, uuid.UUID(r.json()["id"]))
    planner.save_plan(db, t, plan)
    db.flush()
    assert client.get("/trips/{}".format(t.id), headers=auth.headers).json()["plan_checks"][0]["fix"]
