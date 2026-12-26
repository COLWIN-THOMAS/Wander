"""Stops get linked to their real place (photo + map pin), and swaps/skips can be undone."""
import uuid

from app.models.trip import Trip
from app.services import edits, google_places, locate, planner
from app.services.itinerary_view import load_days
from tests.conftest import sample_plan
from tests.test_edits import fake_pick, owned_items

PHOTO = "places/{}/photos/abc123"


def place(pid, name, lat=15.5, lon=73.8):
    return {"id": pid, "displayName": {"text": name}, "location": {"latitude": lat, "longitude": lon},
            "photos": [{"name": PHOTO.format(pid)}]}


class TestSamePlace:
    def test_close_names_match_and_different_ones_dont(self):
        assert locate.same_place("Hawa Mahal", "Hawa Mahal Palace", "Jaipur")
        assert locate.same_place("Baga Beach, Goa", "Baga Beach", "Goa")
        assert not locate.same_place("City Palace", "Jal Mahal", "Jaipur")
        assert not locate.same_place("Fish Curry Rice", "Rice Bowl Cafe", "Goa")


class TestLocateTrip:
    def test_stops_get_coords_and_photos_and_transport_is_skipped(self, db, trip, monkeypatch):
        searches = []

        def search(dest, category, query_term=None):
            searches.append(query_term)
            return [place("pid" + str(len(searches)), query_term)]

        monkeypatch.setattr(google_places, "search_places", search)
        monkeypatch.setattr(google_places, "recent_search_results", lambda: [place("baga", "Baga Beach")])
        owned = db.get(Trip, uuid.UUID(trip.id))
        found = locate.locate_trip(db, owned)

        assert "Baga Beach" not in searches  # matched from the planner's recent search, no new call
        assert not any("Taxi" in (s or "") for s in searches)
        items = [i for d in load_days(db, owned.id) for i in d["items"]]
        baga = next(i for i in items if i["place_name"] == "Baga Beach")
        assert baga["place_id"] == "baga" and baga["lat"] == 15.5
        assert baga["photo"].startswith("/places/photo?") and "sig=" in baga["photo"]
        assert found == sum(1 for i in items if i["place_id"])

        searches.clear()
        assert locate.locate_trip(db, owned) == 0 and searches == []  # each stop is looked up only once

    def test_unmatched_stop_is_marked_and_outage_is_retried_later(self, db, trip, monkeypatch):
        monkeypatch.setattr(google_places, "recent_search_results", lambda: [])
        monkeypatch.setattr(google_places, "search_places", lambda *a, **k: [place("x", "Something Else Entirely")])
        owned = db.get(Trip, uuid.UUID(trip.id))
        locate.locate_trip(db, owned)
        assert all(i.place_id == "" for i in owned_items(db, owned) if i.category != "transport")

        for i in owned_items(db, owned):
            i.place_id = None

        def down(*a, **k):
            raise google_places.PlacesError("down")

        monkeypatch.setattr(google_places, "search_places", down)
        locate.locate_trip(db, owned)
        assert all(i.place_id is None for i in owned_items(db, owned))

    def test_photo_links_are_stable_for_browser_caching(self):
        from app.services.itinerary_view import photo_link

        assert photo_link(PHOTO.format("a")) == photo_link(PHOTO.format("a"))
        assert photo_link(None) is None

    def test_swap_forgets_the_old_location(self, db, trip, monkeypatch):
        owned = db.get(Trip, uuid.UUID(trip.id))
        item = next(i for i in owned_items(db, owned) if i.place_name == "Baga Beach")
        item.place_id, item.lat, item.photo_name = "baga", 15.5, PHOTO.format("baga")
        pick, _ = fake_pick("Candolim Beach")
        monkeypatch.setattr(planner, "suggest_replacement", pick)
        edits.swap_item(db, owned, item)
        assert item.place_id is None and item.lat is None and item.photo_name is None


class TestUndo:
    def test_undo_a_swap_puts_the_old_stop_back(self, client, auth, trip, db, monkeypatch):
        pick, _ = fake_pick("Candolim Beach")
        monkeypatch.setattr(planner, "suggest_replacement", pick)
        owned = db.get(Trip, uuid.UUID(trip.id))
        baga = next(i for i in owned_items(db, owned) if i.place_name == "Baga Beach")

        r = client.post("/itinerary/{}/items/{}/swap".format(trip.id, baga.id), headers=auth.headers, json={})
        undo = r.json()["undo"]
        assert undo["place_name"] == "Baga Beach" and undo["item_id"] == str(baga.id)

        r = client.post("/itinerary/{}/undo".format(trip.id), headers=auth.headers, json=undo)
        assert r.status_code == 200, r.text
        names = [i["place_name"] for d in r.json()["days"] for i in d["items"]]
        assert "Baga Beach" in names and "Candolim Beach" not in names
        db.refresh(owned)
        assert "Baga Beach" not in (owned.skipped_places or [])  # it's wanted again

    def test_undo_a_skip_brings_the_stop_back(self, client, auth, trip, db):
        owned = db.get(Trip, uuid.UUID(trip.id))
        stop = next(i for i in owned_items(db, owned) if i.place_name == "Anjuna Beach 2")
        r = client.delete("/itinerary/{}/items/{}".format(trip.id, stop.id), headers=auth.headers)
        undo = r.json()["undo"]
        assert undo["item_id"] is None

        r = client.post("/itinerary/{}/undo".format(trip.id), headers=auth.headers, json=undo)
        assert r.status_code == 200, r.text
        day2 = next(d for d in r.json()["days"] if d["day_number"] == undo["day_number"])
        assert "Anjuna Beach 2" in [i["place_name"] for i in day2["items"]]

        r = client.post("/itinerary/{}/undo".format(trip.id), headers=auth.headers, json=undo)  # a double tap
        day2 = next(d for d in r.json()["days"] if d["day_number"] == undo["day_number"])
        assert [i["place_name"] for i in day2["items"]].count("Anjuna Beach 2") == 1

    def test_cannot_undo_into_someone_elses_trip(self, client, auth, trip, db):
        from tests.conftest import register

        other, _ = register(client)
        body = {"day_number": 1, "place_name": "Sneaky Cafe", "category": "restaurant", "estimated_cost": 100}
        assert client.post("/itinerary/{}/undo".format(trip.id), headers=other, json=body).status_code == 404


class TestBestPhoto:
    def test_prefers_a_big_landscape_visitor_photo_over_a_small_stock_preview(self):
        photos = [
            {"name": PHOTO.format("a"), "widthPx": 612, "heightPx": 408, "authorAttributions": [{"displayName": "Stock"}]},
            {"name": PHOTO.format("b"), "widthPx": 3000, "heightPx": 4000},
            {"name": PHOTO.format("c"), "widthPx": 4032, "heightPx": 3024, "authorAttributions": [{"displayName": "Kev P"}]},
        ]
        best = locate.best_photo(photos)
        assert best["name"] == PHOTO.format("c") and locate.author_of(best) == "Kev P"

    def test_falls_back_to_whatever_there_is(self):
        assert locate.best_photo([{"name": PHOTO.format("a"), "widthPx": 400}])["name"] == PHOTO.format("a")
        assert locate.best_photo([{"name": "not-a-photo"}]) is None


class TestLiveProgress:
    def test_days_are_reported_as_they_are_written(self):
        from app.services import progress

        partial = '{"days": [{"day_number": 1, "city": "Goa", "items": [{"place_name": "Baga Beach", "category": "attraction", "estimated_cost": 0}]}, {"day_numb'
        assert [d["day_number"] for d in planner.completed_days(partial)] == [1]
        with progress.tracking("u:s"):
            progress.highlights(["Bom Jesus Basilica"])
            progress.day(1, "Goa", ["Baga Beach"])
            mid = progress.get("u:s")
        assert mid["days"][0]["places"] == ["Baga Beach"] and mid["highlights"] == ["Bom Jesus Basilica"] and not mid["done"]
        assert progress.get("u:s")["done"]
        progress.day(2, "Goa", ["x"])  # outside tracking: ignored
        assert len(progress.get("u:s")["days"]) == 1

    def test_progress_is_private_to_its_owner(self, client, auth):
        from app.services import conversation, progress

        sid = "11111111-1111-1111-1111-111111111111"
        me = client.get("/auth/me", headers=auth.headers).json()["id"]
        with progress.tracking(conversation.progress_key(me, sid)):
            progress.stage("writing", "Writing your days…")
            mine = client.get("/chat/{}/progress".format(sid), headers=auth.headers).json()
        assert mine["stage"] == "writing"
        from tests.conftest import register

        other, _ = register(client)
        assert client.get("/chat/{}/progress".format(sid), headers=other).json()["stage"] == "idle"


class TestFastPlanning:
    def test_nightly_cap_leaves_room_for_the_rest_of_the_trip(self):
        assert planner.nightly_cap({"budget_total": 18000, "days_count": 3}) == 4000.0  # 45% over 2 nights
        assert planner.nightly_cap({"budget_total": 5000, "days_count": 1}) is None  # day trip: no stay

    def test_only_affordable_stays_are_offered(self, monkeypatch):
        from app.services import hotel_prices

        hotels = {
            None: [{"id": "lux", "displayName": {"text": "Lake Palace"}, "rating": 4.9},
                   {"id": "mid", "displayName": {"text": "Haveli Inn"}, "rating": 4.4}],
            "budget and mid-range hotels": [{"id": "home", "displayName": {"text": "Ghat Homestay"}, "rating": 4.6},
                                            {"id": "hos", "displayName": {"text": "Zostel"}, "rating": 4.5}],
        }
        terms = []

        def search(dest, cat, query_term=None):
            if cat == "hotel":
                terms.append(query_term)
                return hotels[query_term]
            return []

        monkeypatch.setattr(google_places, "search_places", search)
        monkeypatch.setattr(hotel_prices, "estimate", lambda d, places, season=None: {
            "lake palace": 55000.0, "haveli inn": 3800.0, "ghat homestay": 2500.0, "zostel": 900.0})
        text, _, prices = planner.gather_candidates("Udaipur", 15, None, 4000.0)
        assert "budget and mid-range hotels" in terms
        assert "Lake Palace" not in text and all(n in text for n in ("Haveli Inn", "Ghat Homestay", "Zostel"))
        assert "stay budget of ~Rs 4000/night" in text and prices["haveli inn"] == 3800.0

    def test_the_build_waits_for_a_running_warm_up_instead_of_searching_twice(self, monkeypatch):
        import threading
        import time

        order, gate = [], threading.Event()

        def slow_warm_up(*args):
            gate.wait(5)
            order.append("warm-up done")

        monkeypatch.setattr(planner, "gather_candidates", lambda *a: (order.append("build searched"), ("", {}, {}))[1])
        monkeypatch.setattr(planner, "_request_plan", lambda *a: sample_plan(1))
        slots = {"destination": "Goa", "budget_total": 10000, "days_count": 1, "preferences": []}
        key = planner._prefetch_key("Goa", slots)
        planner._prefetching[key] = (time.time(), planner._prefetch_pool.submit(slow_warm_up))
        threading.Timer(0.3, gate.set).start()
        try:
            planner.create_plan(slots)
        finally:
            planner._prefetching.pop(key, None)
        assert order == ["warm-up done", "build searched"]  # by then the caches are warm, so this search is instant

    def test_big_budgets_are_not_offered_only_bare_bones_rooms(self, monkeypatch):
        from app.services import hotel_prices

        hotels = [{"id": n, "displayName": {"text": n}, "rating": 4.5} for n in ("Cheap A", "Cheap B", "Good A", "Good B", "Good C")]
        monkeypatch.setattr(google_places, "search_places", lambda d, c, query_term=None: hotels if c == "hotel" else [])
        monkeypatch.setattr(hotel_prices, "estimate", lambda d, places, season=None: {
            "cheap a": 1500.0, "cheap b": 2000.0, "good a": 6000.0, "good b": 8000.0, "good c": 9500.0})
        text, _, _ = planner.gather_candidates("Varanasi", 15, None, 10000.0)
        assert "Good A" in text and "Cheap A" not in text

    def test_a_plain_budget_is_never_multiplied_by_the_days(self):
        from app.services import llm
        from app.services.conversation import _keep_stated_total

        e = llm.Extraction(budget_total=45000, days_count=3)
        _keep_stated_total(e, "3 days in Varanasi from 15 February, budget 15000 rupees", {})
        assert e.budget_total == 15000
        e = llm.Extraction(budget_total=9000, days_count=3)
        _keep_stated_total(e, "about 3000 per day", {})
        assert e.budget_total == 9000
