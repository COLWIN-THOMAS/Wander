"""Group trips (costs for everyone, rooms for two) and the one-step quick form."""
import uuid

from app.models.trip import Trip
from app.services import conversation, llm, planner
from tests.conftest import sample_plan


class TestTravellers:
    def test_two_people_share_a_room(self):
        assert [planner.rooms_for(n) for n in (1, 2, 3, 4, 5)] == [1, 1, 2, 2, 3]

    def test_the_nightly_limit_is_per_room(self):
        solo = planner.nightly_cap({"budget_total": 40000, "days_count": 3})
        four = planner.nightly_cap({"budget_total": 40000, "days_count": 3, "travellers": 4})
        assert solo == 9000.0 and four == 4500.0  # same money, two rooms to pay for

    def test_stay_cost_is_room_rate_times_rooms(self):
        plan = sample_plan(2)
        hotel = next(i for i in plan.days[0].items if i.category == "hotel")
        planner._apply_hotel_price_overrides(plan, {hotel.place_name.strip().lower(): 3000.0}, rooms=2)
        assert hotel.estimated_cost == 6000.0

    def test_chat_picks_up_the_group_size(self):
        slots, changed, errors = conversation.merge_slots({}, llm.Extraction(travellers=4))
        assert slots["travellers"] == 4 and changed == {"travellers": 4} and not errors
        _, _, errors = conversation.merge_slots({}, llm.Extraction(travellers=40))
        assert errors
        recap = conversation.recap({"destination": "Goa", "budget_total": 20000, "days_count": 3,
                                    "preferences": ["food"], "travellers": 4})
        assert "Travellers: 4 people" in recap

    def test_planner_is_told_the_group_and_rooms(self, monkeypatch):
        seen = {}

        def grab(client, params):
            seen["user"] = params["messages"][0]["content"]
            return sample_plan(2)

        monkeypatch.setattr(planner, "_stream_plan", grab)
        monkeypatch.setattr(llm, "get_client", lambda: object())
        monkeypatch.setattr(planner, "_planner_client", lambda *a: object())
        planner._request_plan({"destination": "Goa", "budget_total": 30000, "days_count": 2, "travellers": 3}, "", None)
        assert '"travellers": 3' in seen["user"] and '"rooms": 2' in seen["user"]


class TestQuickForm:
    def test_one_step_plan_with_group_and_default_interests(self, client, auth, db, fake_llm):
        sid = str(uuid.uuid4())
        r = client.post("/chat/quick", headers=auth.headers, json={
            "session_id": sid, "destination": "Goa", "budget_total": 30000, "days_count": 3, "travellers": 4})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["conversation_state"] == "GENERATE_PLAN" and body["trip_id"]
        assert fake_llm.last_slots["travellers"] == 4 and fake_llm.last_slots["preferences"] == ["sightseeing", "food"]
        assert fake_llm.calls == []  # no chat model calls at all
        assert db.get(Trip, uuid.UUID(body["trip_id"])).travellers == 4

        again = client.post("/chat/quick", headers=auth.headers, json={
            "session_id": sid, "destination": "Goa", "budget_total": 30000, "days_count": 3})
        assert again.status_code == 409  # that session already made its trip

    def test_bad_values_are_explained(self, client, auth, fake_llm):
        r = client.post("/chat/quick", headers=auth.headers, json={
            "session_id": str(uuid.uuid4()), "destination": "Goa", "budget_total": 30000, "days_count": 3,
            "start_date": "2001-01-01"})
        assert r.status_code == 422

    def test_prefetch_returns_at_once(self, client, auth, monkeypatch):
        seen = {}
        monkeypatch.setattr(planner, "prefetch", lambda slots: seen.update(slots))
        r = client.post("/chat/prefetch", headers=auth.headers, json={"destination": "Jaipur", "budget_total": 20000, "days_count": 3})
        assert r.status_code == 202 and seen["destination"] == "Jaipur"


class TestSamples:
    def test_a_sample_is_a_clean_anonymous_copy_anyone_can_open(self, client, db, trip):
        from app.services import samples

        source = db.get(Trip, uuid.UUID(trip.id))
        copy = samples.copy_as_sample(db, source)
        assert copy.user_id != source.user_id and copy.share_token

        cards = client.get("/public/samples").json()["samples"]
        card = next(c for c in cards if c["token"] == copy.share_token)
        assert card["destination"] == source.destination and card["estimated_total"] > 0
        assert card["stays"] and card["stays"][0]["name"] and card["stays"][0]["nightly"] > 0

        shared = client.get("/public/trips/" + copy.share_token).json()
        assert shared["sample"] is True and shared["traveller"] is None and shared["estimated_total"] > 0
        assert not any(i["visited"] for d in shared["days"] for i in d["items"])
