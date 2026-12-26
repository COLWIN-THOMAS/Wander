"""Long trips: mapped into bases by area (H3 + day-trip merging), ordered without backtracking, days
shared fairly, and planned in parts - the first right away, the rest in the background - with no
place repeated anywhere in the trip. No paid calls: Google and the planner are stubbed."""
import uuid

import pytest

from app.services import longtrip, planner, regions
from app.services.planner import ItineraryPlan, PlannedDay, PlannedItem

# real coordinates, Google-style addresses, rough review counts
KERALA = [
    ("Fort Kochi Beach", 9.9658, 76.2421, 4.4, 40000, "Fort Kochi, Kochi, Kerala 682001, India"),
    ("Mattancherry Palace", 9.9580, 76.2594, 4.3, 25000, "Mattancherry, Kochi, Kerala 682002, India"),
    ("Jew Town", 9.9573, 76.2601, 4.4, 20000, "Jew Town, Kochi, Kerala 682002, India"),
    ("Marine Drive", 9.9771, 76.2773, 4.4, 60000, "Marine Drive, Kochi, Kerala 682031, India"),
    ("Alappuzha Beach", 9.4931, 76.3170, 4.4, 50000, "Alappuzha, Kerala 688012, India"),
    ("Vembanad Backwaters", 9.5900, 76.3900, 4.6, 30000, "Alappuzha, Kerala 688013, India"),
    ("Eravikulam National Park", 10.1490, 77.0560, 4.5, 45000, "Munnar, Kerala 685612, India"),
    ("Tea Museum", 10.0950, 77.0670, 4.3, 30000, "Munnar, Kerala 685612, India"),
    ("Mattupetty Dam", 10.1060, 77.1240, 4.4, 35000, "Munnar, Kerala 685616, India"),
    ("Top Station", 10.1300, 77.2470, 4.6, 20000, "Munnar, Kerala 685615, India"),
    ("Periyar Tiger Reserve", 9.4630, 77.2370, 4.4, 30000, "Thekkady, Kumily, Kerala 685536, India"),
    ("Spice Plantation Kumily", 9.6050, 77.1700, 4.5, 10000, "Kumily, Thekkady, Kerala 685509, India"),
    ("Varkala Cliff", 8.7340, 76.7030, 4.6, 40000, "Varkala, Kerala 695141, India"),
    ("Papanasam Beach", 8.7320, 76.7070, 4.5, 30000, "Varkala, Kerala 695141, India"),
    ("Padmanabhaswamy Temple", 8.4830, 76.9440, 4.7, 70000, "Thiruvananthapuram, Kerala 695023, India"),
    ("Kovalam Beach", 8.4000, 76.9790, 4.4, 60000, "Kovalam, Thiruvananthapuram, Kerala 695527, India"),
]


def spots():
    return [regions.Spot(name=n, lat=la, lon=lo, weight=r * __import__("math").log10(10 + c), address=a) for n, la, lo, r, c, a in KERALA]


def google_results(destination, term):
    return [{"id": n, "displayName": {"text": n}, "location": {"latitude": la, "longitude": lo}, "rating": r,
             "userRatingCount": c, "formattedAddress": a} for n, la, lo, r, c, a in KERALA]


class TestMapping:
    def test_areas_follow_day_trip_distances(self):
        areas = regions.areas_of(spots())
        towns = [regions.town_of(a) for a in areas]
        munnar = next(a for a in areas if regions.town_of(a) == "Munnar")
        assert {s.name for s in munnar.spots} >= {"Tea Museum", "Mattupetty Dam", "Eravikulam National Park"}
        assert all(regions._km(munnar.lat, munnar.lon, s.lat, s.lon) * regions.ROAD_FACTOR <= regions.DAY_TRIP_KM for s in munnar.spots)
        assert "Kochi" in towns and not any("Munnar" in t for t in towns if t != "Munnar")

    def test_fifteen_days_become_a_route_of_bases(self, monkeypatch):
        monkeypatch.setattr(regions, "_search", google_results)
        route = regions.plan_route("Kerala", 15, ["nature"])
        assert 3 <= len(route) <= 5 and sum(s.days for s in route) == 15
        assert all(s.days >= regions.MIN_DAYS for s in route)
        assert [s.from_day for s in route] == [1] + [s.to_day + 1 for s in route[:-1]] and route[-1].to_day == 15
        assert route[0].transfer_km == 0 and all(s.transfer_km > 0 for s in route[1:])
        assert len({s.base for s in route}) == len(route)
        # no backtracking: the visiting order is no longer than any other order starting at the same base
        import itertools
        def length(order):
            return sum(regions._km(a.lat, a.lon, b.lat, b.lon) for a, b in zip(order, order[1:]))
        best = min(length([route[0]] + list(p)) for p in itertools.permutations(route[1:]))
        assert length(route) <= best * 1.15

    def test_days_follow_how_much_there_is_to_see(self):
        big, small = regions.Area(spots=spots()[6:10]), regions.Area(spots=spots()[10:12])
        big.recentre(), small.recentre()
        assert regions.allocate_days([big, small], 8) == [5, 3] or regions.allocate_days([big, small], 8)[0] > 4
        assert sum(regions.allocate_days([big, small], 9)) == 9

    def test_short_trips_are_not_split(self):
        assert not longtrip.is_long({"days_count": 5}) and longtrip.is_long({"days_count": 15})


_unique = __import__("itertools").count(1)


def fake_plan(slots, attempts=2, avoid=None, **kw):
    """A believable plan for one part: unique names per area, a hotel every night of the part (none on the
    trip's last day), and one deliberate repeat of a famous place to prove repeats get caught."""
    area = slots["destination"].split(",")[0]
    n = next(_unique)  # each request writes its own place names, like the real planner with its avoid list
    days = []
    for d in range(1, slots["days_count"] + 1):
        items = [PlannedItem(place_name="{} Homestay".format(area), category="hotel", estimated_cost=1500, time_slot="morning"),
                 PlannedItem(place_name="{} Cafe {}-{}".format(area, n, d), category="restaurant", estimated_cost=200, time_slot="morning"),
                 PlannedItem(place_name="{} Sight {}-{}".format(area, n, d), category="attraction", estimated_cost=100, time_slot="afternoon"),
                 PlannedItem(place_name="{} Dinner {}-{}".format(area, n, d), category="restaurant", estimated_cost=300, time_slot="night")]
        if d == slots["days_count"] and slots.get("final_segment") is not False:
            items = items[1:]
        days.append(PlannedDay(day_number=d, items=items))
    if area != "Kochi":
        days[0].items[2].place_name = "Fort Kochi Beach"  # a famous sight another part already has: must be replaced
    else:
        days[0].items[2].place_name = "Fort Kochi Beach"
    return ItineraryPlan(days=days)


@pytest.fixture()
def jobs(monkeypatch, db):
    """Background parts wait in the job table, then the test runs them (as the dispatcher would)."""
    from app.models.plan_job import PlanJob

    class Queue:
        def __len__(self):
            return db.query(PlanJob).filter(PlanJob.status == "queued").count()

        def __bool__(self):
            return len(self) > 0
    queue = Queue()

    class Shared:
        def __getattr__(self, name):
            return getattr(db, name)

        def close(self):
            pass

    monkeypatch.setattr(longtrip, "worker_session", lambda: Shared())
    monkeypatch.setattr(regions, "_search", google_results)
    return queue


def run_all(queue):
    longtrip.run_pending()


class TestBuilding:
    def quick(self, client, auth, days=15):
        r = client.post("/chat/quick", headers=auth.headers, json={
            "session_id": str(uuid.uuid4()), "destination": "Kerala", "budget_total": 90000, "days_count": days,
            "start_date": "2027-01-10", "travellers": 2})
        assert r.status_code == 200, r.text
        return r.json()

    def test_first_part_now_the_rest_in_the_background_with_no_repeats(self, client, auth, db, jobs, monkeypatch):
        monkeypatch.setattr(planner, "create_plan", fake_plan)
        # what the real planner gathers for each area before writing: here, a few spare sights per area
        for area in ("kochi", "munnar", "thekkady", "varkala", "alappuzha", "thiruvananthapuram", "kumily", "kovalam"):
            planner._candidate_info["{}, kerala".format(area)] = {"hours": {}, "restaurants": [], "sights": [
                {"name": "{} Viewpoint {}".format(area.title(), k), "periods": None, "rating": 4.5 - k / 10, "free": True} for k in range(4)]}
        body = self.quick(client, auth)
        assert body["trip_id"] and "bases" in body["reply_text"]
        trip = client.get("/trips/{}".format(body["trip_id"]), headers=auth.headers).json()
        first = trip["build"]["segments"][0]
        assert trip["build"]["status"] == "building" and len(trip["days"]) == first["days"]  # only part 1 so far
        assert jobs  # the rest are queued, to start after the commit

        run_all(jobs)
        trip = client.get("/trips/{}".format(body["trip_id"]), headers=auth.headers).json()
        assert trip["build"]["status"] == "ready"
        assert [d["day_number"] for d in trip["days"]] == list(range(1, 16))
        names = [i["place_name"] for d in trip["days"] for i in d["items"] if i["category"] in ("restaurant", "attraction")]
        assert len(names) == len(set(names)) and names.count("Fort Kochi Beach") == 1  # planned by every part, kept once
        segs = trip["build"]["segments"]
        for s in segs[:-1]:  # every base but the last sleeps there on its last day too
            last = next(d for d in trip["days"] if d["day_number"] == s["to_day"])
            assert any(i["category"] == "hotel" for i in last["items"])
        assert not any(i["category"] == "hotel" for i in trip["days"][-1]["items"])
        assert trip["cities"] == list(dict.fromkeys(s["base"] for s in segs))  # each base once, in route order
        assert trip["days"][segs[1]["from_day"] - 1]["date"] == "2027-01-{:02d}".format(9 + segs[1]["from_day"])

    def test_a_part_that_keeps_failing_can_be_retried(self, client, auth, db, jobs, monkeypatch):
        broken = {"on": True, "calls": 0}

        def flaky(slots, attempts=2, avoid=None, **kw):
            broken["calls"] += 1
            if broken["on"] and broken["calls"] > 1:  # the first part (planned right away) works; the rest fail
                raise planner.PlanError("no")
            return fake_plan(slots, avoid=avoid)
        monkeypatch.setattr(planner, "create_plan", flaky)
        body = self.quick(client, auth, days=9)
        run_all(jobs)
        trip = client.get("/trips/{}".format(body["trip_id"]), headers=auth.headers).json()
        assert trip["build"]["status"] == "partial" and any(s["status"] == "failed" for s in trip["build"]["segments"])
        broken["on"] = False
        r = client.post("/trips/{}/build/retry".format(body["trip_id"]), headers=auth.headers)
        assert r.status_code == 200 and r.json()["restarted"] >= 1
        run_all(jobs)
        trip = client.get("/trips/{}".format(body["trip_id"]), headers=auth.headers).json()
        assert trip["build"]["status"] == "ready" and len(trip["days"]) == 9

    def test_parts_get_their_dates_budget_and_arrival(self, monkeypatch):
        monkeypatch.setattr(regions, "_search", google_results)
        slots = {"destination": "Kerala", "budget_total": 60000.0, "days_count": 12, "travellers": 2,
                 "start_date": "2027-02-01", "preferences": []}
        route = longtrip.route_for(slots)
        shares = longtrip._budget_shares(slots, route)
        assert abs(sum(shares) - 60000) < 60000 * 0.02  # the whole budget, moves included
        assert route[0].days == longtrip.FIRST_DAYS  # the part the traveller waits for is short
        second = longtrip.part_slots(slots, route, 1, shares[1])
        assert second["start_date"] == "2027-02-{:02d}".format(route[1].from_day)
        assert route[1].continues and "move from" not in second["instructions"]  # same base, no move
        k = next(j for j, c in enumerate(route) if j and not c.continues)  # the first new base
        moved = longtrip.part_slots(slots, route, k, shares[k])
        assert moved["final_segment"] is False and "move from {}".format(route[k - 1].base) in moved["instructions"]
        assert longtrip.part_slots(slots, route, len(route) - 1, shares[-1])["final_segment"] is True


class TestSpeed:
    """Every chunk is short (fast to write) and every chunk after the first starts at the same time."""

    def test_chunks_are_at_most_four_days_and_share_a_base_stay(self, monkeypatch):
        monkeypatch.setattr(regions, "_search", google_results)
        chunks = longtrip.route_for({"destination": "Kerala", "days_count": 30, "budget_total": 200000.0, "preferences": []})
        assert sum(c.days for c in chunks) == 30 and max(c.days for c in chunks) <= longtrip.CHUNK_DAYS
        assert [c.from_day for c in chunks] == [1] + [c.to_day + 1 for c in chunks[:-1]]
        later = [c for c in chunks if c.continues]
        assert later and all(c.transfer_km == 0 for c in later)  # no move inside a base
        assert len(chunks) - 1 <= longtrip.PARALLEL  # one wave: everything after the first runs at once
        slots = {"destination": "Kerala", "days_count": 30, "budget_total": 200000.0, "travellers": 2}
        shares = longtrip._budget_shares(slots, chunks)
        cont = next(i for i, c in enumerate(chunks) if c.continues)
        text = longtrip.part_slots(slots, chunks, cont, shares[cont])["instructions"]
        assert "FIRST hotel" in text and "move from" not in text

    def test_thirty_days_queue_every_chunk_at_once(self, client, auth, db, jobs, monkeypatch):
        monkeypatch.setattr(planner, "create_plan", fake_plan)
        r = client.post("/chat/quick", headers=auth.headers, json={
            "session_id": str(uuid.uuid4()), "destination": "Kerala", "budget_total": 200000, "days_count": 30, "travellers": 2})
        assert r.status_code == 200 and r.json()["trip_id"]
        trip = client.get("/trips/{}".format(r.json()["trip_id"]), headers=auth.headers).json()
        assert len(jobs) == len(trip["build"]["segments"]) - 1  # all queued together, not one after another
        run_all(jobs)
        trip = client.get("/trips/{}".format(r.json()["trip_id"]), headers=auth.headers).json()
        assert trip["build"]["status"] == "ready" and [d["day_number"] for d in trip["days"]] == list(range(1, 31))

    def test_adjusting_a_long_trip_keeps_started_days_and_rebuilds_the_rest_in_chunks(self, client, auth, db, jobs, monkeypatch):
        from app.models.day import Day
        from app.models.itinerary_item import ItineraryItem
        monkeypatch.setattr(planner, "create_plan", fake_plan)
        r = client.post("/chat/quick", headers=auth.headers, json={
            "session_id": str(uuid.uuid4()), "destination": "Kerala", "budget_total": 90000, "days_count": 10, "travellers": 2})
        tid = r.json()["trip_id"]
        run_all(jobs)
        day1 = db.query(Day).filter(Day.trip_id == uuid.UUID(tid), Day.day_number == 1).one()
        first_stop = db.query(ItineraryItem).filter(ItineraryItem.day_id == day1.id).order_by(ItineraryItem.order_in_day).all()[1]
        first_stop.visited = True  # day 1 has started
        db.flush()
        kept = first_stop.place_name
        r = client.post("/itinerary/{}/regenerate".format(tid), headers=auth.headers, json={"changes": {"days_count": 14}})
        assert r.status_code == 200, r.text
        run_all(jobs)
        trip = client.get("/trips/{}".format(tid), headers=auth.headers).json()
        assert [d["day_number"] for d in trip["days"]] == list(range(1, 15)) and trip["build"]["status"] == "ready"
        assert any(i["place_name"] == kept for i in trip["days"][0]["items"])  # the started day is untouched


def test_a_repeat_with_nothing_to_swap_in_is_removed_if_the_day_keeps_a_sight():
    plan = ItineraryPlan(days=[PlannedDay(day_number=1, items=[
        PlannedItem(place_name="Fort Kochi Beach", category="attraction", estimated_cost=0),
        PlannedItem(place_name="Jew Town", category="attraction", estimated_cost=0),
        PlannedItem(place_name="Kashi Cafe", category="restaurant", estimated_cost=300)])])
    longtrip._drop_repeats(plan, ["Fort Kochi Beach"])
    assert [i.place_name for i in plan.days[0].items] == ["Jew Town", "Kashi Cafe"]
    assert plan._checks[0]["fix"] == "Removed from this day"


class TestLiveRunFindings:
    """Cases from the real 20-day Kerala run."""

    def test_places_outside_the_region_are_dropped(self):
        delhi = regions.Spot(name="Kerala House", lat=28.62, lon=77.21, weight=12.0, address="Jantar Mantar Road, New Delhi, Delhi 110001, India")
        kept = regions.in_region(spots() + [delhi], "Kerala")
        assert "Kerala House" not in [s.name for s in kept] and len(kept) == len(KERALA)

    def test_the_route_is_the_shortest_with_no_backtracking(self):
        import itertools
        areas = regions.areas_of(spots())
        order = regions.order_bases(areas)
        def length(o):
            return sum(regions._km(a.lat, a.lon, b.lat, b.lon) for a, b in zip(o, o[1:]))
        assert abs(length(order) - min(length(p) for p in itertools.permutations(areas))) < 1e-6

    def test_towns_get_the_name_travellers_use(self):
        munnar = [regions.Spot(name=n, lat=10.09, lon=77.06, weight=10, address=a) for n, a in [
            ("Munnar Tea Museum", "Nullatanni, Kannan Devan Hills, Munnar, Kerala 685612, India"),
            ("Eravikulam National Park", "Kannan Devan Hills, Kerala 685612, India"),
            ("Mattupetty Dam", "Kannan Devan Hills, Kerala 685616, India"),
            ("Munnar Blossom Park", "Munnar, Kerala 685612, India")]]
        area = regions.Area(spots=munnar)
        area.recentre()
        assert regions.town_of(area) == "Munnar"


def test_bases_get_the_names_travellers_use_from_one_small_ai_call(monkeypatch):
    """The real name_bases (the autouse stub is undone here) with a stubbed Claude reply."""
    from types import SimpleNamespace
    from app.services import llm
    real = regions._real_name_bases
    monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(messages=SimpleNamespace(parse=lambda **kw: SimpleNamespace(
        parsed_output=regions._BaseNames(bases=[regions._BaseName(index=0, town="Athirappilly"), regions._BaseName(index=1, town="Varkala")]),
        model="claude-haiku-4-5", usage=None))))
    a = regions.Area(spots=[regions.Spot("Vazhachal Waterfalls", 10.29, 76.57, 10, "Athirappilly Rd, Pariyaram, Keralam 680721, India")])
    b = regions.Area(spots=[regions.Spot("Edava Beach, Varkala", 8.76, 76.69, 10, "Edava, Keralam 695311, India")])
    for x in (a, b):
        x.recentre()
    assert real([a, b], "Kerala") == ["Athirappilly", "Varkala"]
    monkeypatch.setattr(llm, "get_client", lambda: (_ for _ in ()).throw(llm.LLMUnavailable("down")))
    assert real([a, b], "Kerala") == [regions.town_of(a), regions.town_of(b)]  # falls back, never blocks the trip


class TestQueue:
    """Background parts live in the database, so a restart doesn't lose them."""

    def test_a_part_left_running_by_a_restart_is_picked_up_again(self, client, auth, db, jobs, monkeypatch):
        import datetime
        from app.models.plan_job import PlanJob
        monkeypatch.setattr(planner, "create_plan", fake_plan)
        tid = TestBuilding().quick(client, auth, days=9)["trip_id"]
        job = db.query(PlanJob).filter(PlanJob.trip_id == uuid.UUID(tid)).order_by(PlanJob.part).first()
        # the server claimed it and then stopped: it's "running" with a lease that has run out
        job.status, job.attempts = "running", 1
        job.run_after = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=1)
        db.flush()
        run_all(jobs)
        trip = client.get("/trips/{}".format(tid), headers=auth.headers).json()
        assert trip["build"]["status"] == "ready" and len(trip["days"]) == 9
        assert {j.status for j in db.query(PlanJob).filter(PlanJob.trip_id == uuid.UUID(tid))} == {"done"}

    def test_a_job_still_within_its_lease_is_left_to_its_server(self, client, auth, db, jobs, monkeypatch):
        import datetime
        from app.models.plan_job import PlanJob
        monkeypatch.setattr(planner, "create_plan", fake_plan)
        tid = TestBuilding().quick(client, auth, days=9)["trip_id"]
        busy = db.query(PlanJob).filter(PlanJob.trip_id == uuid.UUID(tid)).order_by(PlanJob.part).first()
        busy.status = "running"
        busy.run_after = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=4)
        db.flush()
        run_all(jobs)
        trip = client.get("/trips/{}".format(tid), headers=auth.headers).json()
        assert trip["build"]["status"] == "building"  # that one part is still someone else's

    def test_replanning_drops_the_old_plans_background_work(self, client, auth, db, jobs, monkeypatch):
        from app.models.plan_job import PlanJob
        from app.models.trip import Trip
        monkeypatch.setattr(planner, "create_plan", fake_plan)
        tid = uuid.UUID(TestBuilding().quick(client, auth, days=9)["trip_id"])
        old = {j.id for j in db.query(PlanJob).filter(PlanJob.trip_id == tid)}
        trip = db.query(Trip).filter(Trip.id == tid).one()
        slots = dict(longtrip.slots_of(trip), days_count=12, budget_total=120000.0)
        longtrip.start(db, trip, slots, longtrip.route_for(slots), trip.user_id)  # a new plan for the trip
        db.flush()
        assert not old & {j.id for j in db.query(PlanJob).filter(PlanJob.trip_id == tid)}  # the old parts are gone
        run_all(jobs)
        trip = client.get("/trips/{}".format(tid), headers=auth.headers).json()
        assert [d["day_number"] for d in trip["days"]] == list(range(1, 13)) and trip["build"]["status"] == "ready"


class TestEditingWhileBuilding:
    def test_changing_the_whole_trip_waits_but_planned_days_can_be_edited(self, client, auth, db, jobs, monkeypatch):
        monkeypatch.setattr(planner, "create_plan", fake_plan)
        tid = TestBuilding().quick(client, auth, days=12)["trip_id"]
        r = client.post("/itinerary/{}/regenerate".format(tid), headers=auth.headers, json={"changes": {"budget_total": 80000}})
        assert r.status_code == 409 and "still planning days 3-12" in r.json()["detail"]
        r = client.post("/itinerary/{}/days/9/add".format(tid), headers=auth.headers, json={"wish": "a famous church"})
        assert r.status_code == 409 and "Day 9 is still being planned" in r.json()["detail"]
        trip = client.get("/trips/{}".format(tid), headers=auth.headers).json()
        stop = next(i for i in trip["days"][0]["items"] if i["category"] == "attraction")
        assert client.delete("/itinerary/{}/items/{}".format(tid, stop["id"]), headers=auth.headers).status_code == 200
        run_all(jobs)
        r = client.post("/itinerary/{}/regenerate".format(tid), headers=auth.headers, json={"changes": {"budget_total": 80000}})
        assert r.status_code == 200, r.text  # all planned: the whole trip can change again


def test_avas_reply_names_each_base_once(client, auth, db, jobs, monkeypatch):
    monkeypatch.setattr(planner, "create_plan", fake_plan)
    reply = TestBuilding().quick(client, auth, days=15)["reply_text"]
    trip_bases = reply.split("around it: ")[1].split(".")[0].split(" → ")
    names = [b.rsplit(" (", 1)[0] for b in trip_bases]
    assert len(names) == len(set(names)) and sum(int(b.rsplit("(", 1)[1].split()[0]) for b in trip_bases) == 15
    assert "Days 1-2" in reply and "the rest of {}".format(names[0]) in reply
