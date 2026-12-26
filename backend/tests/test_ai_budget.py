"""Nobody can run up the AI bill: real costs are metered, each person has daily limits, the whole app
has a daily spending cap, and sign-ups per network are limited."""
import uuid
from types import SimpleNamespace

import pytest

from app import config
from app.services import llm, usage
from tests.conftest import register


def fake_response(model="claude-sonnet-5", inp=10_000, out=4_000):
    return SimpleNamespace(model=model, usage=SimpleNamespace(input_tokens=inp, output_tokens=out,
                                                             cache_creation_input_tokens=0, cache_read_input_tokens=0))


class TestMetering:
    def test_cost_uses_real_prices(self):
        # Sonnet 5: $2 in / $10 out per million -> 10k in + 4k out = 0.02 + 0.04
        assert usage.cost_of("claude-sonnet-5", fake_response().usage) == pytest.approx(0.06)
        assert usage.cost_of("claude-haiku-4-5", fake_response(inp=1_000_000, out=0).usage) == pytest.approx(1.0)
        assert usage.cost_of("some-new-model", fake_response(inp=1_000_000, out=0).usage) == pytest.approx(4.0)  # priced high, safe

    def test_every_call_through_call_api_is_recorded(self, ai_meter):
        uid = uuid.uuid4()
        with usage.acting_as(uid, "ask"):
            llm.call_api(lambda: fake_response())
        assert len(ai_meter) == 1 and ai_meter[0].user_id == uid and ai_meter[0].kind == "ask"
        assert float(ai_meter[0].cost_usd) == pytest.approx(0.06)

    def test_the_daily_cap_stops_every_ai_call(self, ai_meter, monkeypatch):
        monkeypatch.setattr(config, "AI_DAILY_BUDGET_USD", 0.10)
        llm.call_api(lambda: fake_response())   # 0.06
        llm.call_api(lambda: fake_response())   # 0.12 -> over
        with pytest.raises(llm.LLMUnavailable) as e:
            llm.call_api(lambda: fake_response())
        assert "short break" in str(e.value)


class TestPersonalLimits:
    def test_plans_per_day(self, client, auth, fake_llm, monkeypatch):
        monkeypatch.setitem(usage.LIMITS, "plan", 2)
        for _ in range(2):
            r = client.post("/chat/quick", headers=auth.headers, json={
                "session_id": str(uuid.uuid4()), "destination": "Goa", "budget_total": 20000, "days_count": 2})
            assert r.json()["trip_id"]
        r = client.post("/chat/quick", headers=auth.headers, json={
            "session_id": str(uuid.uuid4()), "destination": "Goa", "budget_total": 20000, "days_count": 2})
        assert r.json()["trip_id"] is None and "daily limit" in r.json()["reply_text"]

    def test_ai_edits_per_day_but_removing_a_stop_is_free(self, client, auth, trip, monkeypatch, db):
        from app.services import edits
        monkeypatch.setitem(usage.LIMITS, "edit", 1)
        monkeypatch.setattr(edits, "add_item", lambda *a, **k: {"added": "x"})
        assert client.post("/itinerary/{}/days/1/add".format(trip.id), headers=auth.headers, json={"wish": "street food"}).status_code == 200
        r = client.post("/itinerary/{}/days/1/add".format(trip.id), headers=auth.headers, json={"wish": "a temple"})
        assert r.status_code == 429 and "daily limit" in r.json()["detail"]
        item = client.get("/itinerary/{}".format(trip.id), headers=auth.headers).json()["days"][0]["items"][1]
        assert client.delete("/itinerary/{}/items/{}".format(trip.id, item["id"]), headers=auth.headers).status_code == 200

    def test_cached_tips_cost_nothing(self, client, auth, trip, monkeypatch, db):
        from app.models.trip import Trip
        monkeypatch.setitem(usage.LIMITS, "extra", 0)
        t = db.get(Trip, uuid.UUID(trip.id))
        t.tips = {"scams": [], "prices": [], "etiquette": [], "safety": [], "dishes": []}
        db.flush()
        monkeypatch.setitem(usage.LIMITS, "extra", 1)
        for _ in range(3):
            assert client.get("/trips/{}/tips".format(trip.id), headers=auth.headers).status_code == 200


class TestSignups:
    def test_too_many_accounts_from_one_network(self, client, monkeypatch):
        monkeypatch.setattr(config, "SIGNUPS_PER_HOUR_PER_IP", 2)
        register(client)
        register(client)
        r = client.post("/auth/register", json={"email": "third@example.com", "password": "password123", "accept_terms": True})
        assert r.status_code == 429
