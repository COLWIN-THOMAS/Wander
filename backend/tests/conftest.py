import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app as fastapi_app
from app.security import login_throttle
from app.services import llm, planner


@pytest.fixture(autouse=True)
def _no_background_prefetch(monkeypatch):
    from app.services import planner

    monkeypatch.setattr(planner, "prefetch", lambda slots: None)


@pytest.fixture(autouse=True)
def _no_live_hotel_estimates(monkeypatch):
    """Hotel rate estimates are a live LLM call; tests never make one unless they script it themselves."""
    from app.services import hotel_prices
    monkeypatch.setattr(hotel_prices, "estimate", lambda destination, places, season=None: {})


@pytest.fixture(autouse=True)
def _no_background_dispatcher(monkeypatch):
    """Long-trip parts are run by the tests that want them (longtrip.run_pending), never by a thread."""
    from app.services import longtrip
    monkeypatch.setattr(longtrip, "ENABLED", False)


@pytest.fixture(autouse=True)
def _no_live_base_naming(monkeypatch):
    """Naming a long trip's bases is a (small) live LLM call: tests use the address-based names."""
    from app.services import regions
    if not hasattr(regions, "_real_name_bases"):
        regions._real_name_bases = regions.name_bases  # kept for the one test that checks the real thing
    monkeypatch.setattr(regions, "name_bases", lambda areas, region: [regions.town_of(a) for a in areas])


@pytest.fixture(autouse=True)
def _fresh_throttle(monkeypatch):
    from app import config
    from app.services import limits, shared_state
    # tests use in-memory state, never the developer's Redis (tests/test_shared_state.py brings its own)
    monkeypatch.setattr(config, "REDIS_URL", None)
    shared_state.reset_for_tests(None)
    login_throttle.clear()
    limits.clear()
    monkeypatch.setattr(config, "SIGNUPS_PER_HOUR_PER_IP", 0)  # tests make many accounts from one client
    monkeypatch.setattr(config, "SIGNUPS_PER_DAY_PER_IP", 0)
    monkeypatch.setattr(config, "REQUIRE_VERIFIED_FOR_SOCIAL", False)  # tests/test_account_security.py turns it on
    yield
    login_throttle.clear()
    limits.clear()


@pytest.fixture(autouse=True)
def ai_meter(monkeypatch):
    """AI cost records go to a list (not the shared database), and the daily cap reads that list."""
    from app.services import usage
    rows = []
    monkeypatch.setattr(usage, "_persist", rows.append)
    monkeypatch.setattr(usage, "spent_today", lambda: float(sum(r.cost_usd for r in rows)))
    return rows


@pytest.fixture()
def db():
    """Every test runs inside a transaction that is rolled back, so the real database stays clean."""
    connection = engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    outer.rollback()
    connection.close()


@pytest.fixture()
def client(db):
    fastapi_app.dependency_overrides[get_db] = lambda: db
    with TestClient(fastapi_app) as c:
        yield c
    fastapi_app.dependency_overrides.clear()


def register(client, email=None, password="password123"):
    email = email or "{}@example.com".format(uuid.uuid4().hex[:10])
    r = client.post("/auth/register", json={"email": email, "password": password, "accept_terms": True})
    assert r.status_code == 201, r.text
    body = r.json()
    return {"Authorization": "Bearer " + body["access_token"]}, body["user"]


@pytest.fixture()
def auth(client):
    headers, user = register(client)
    return SimpleNamespace(headers=headers, user=user)


def sample_plan(days=2):
    """Day 1 always uses the same fixed names (lots of tests reference "Baga Beach"/"Fish Curry
    Rice" by name); day 2+ uses different ones, since validate_plan now rejects a restaurant or
    attraction repeated across days - a real plan shouldn't send the traveller to the same place twice."""
    items = lambda d: [
        planner.PlannedItem(place_name="Hotel Stay {}".format(d), category="hotel", estimated_cost=800),
        planner.PlannedItem(
            place_name="Baga Beach" if d == 1 else "Anjuna Beach {}".format(d), category="attraction", estimated_cost=0
        ),
        planner.PlannedItem(
            place_name="Fish Curry Rice" if d == 1 else "Goan Thali {}".format(d), category="restaurant", estimated_cost=250
        ),
        planner.PlannedItem(place_name="Local Taxi", category="transport", estimated_cost=300),
    ]
    return planner.ItineraryPlan(days=[planner.PlannedDay(day_number=d, items=items(d)) for d in range(1, days + 1)])


@pytest.fixture()
def trip(client, db, auth):
    """A trip owned by `auth` with a saved 2-day plan."""
    r = client.post(
        "/trips",
        headers=auth.headers,
        json={"destination": "Goa", "budget_total": 15000, "days_count": 2, "preferences": ["food"]},
    )
    assert r.status_code == 201, r.text
    data = r.json()
    from app.models.trip import Trip

    planner.save_plan(db, db.get(Trip, uuid.UUID(data["id"])), sample_plan(2))
    db.flush()
    return SimpleNamespace(id=data["id"], data=data)


@pytest.fixture()
def fake_llm(monkeypatch):
    """Scriptable stand-in for the LLM layer: push Extraction objects, inspect what was called."""
    state = SimpleNamespace(extractions=[], calls=[], fallback_calls=0, plan=sample_plan(3), plan_error=None)

    def extract(state_name, known, history, message):
        state.calls.append((state_name, dict(known), message))
        return state.extractions.pop(0) if state.extractions else llm.Extraction()

    def fallback(state_name, known, history, message):
        state.fallback_calls += 1
        return "LLM fallback reply."

    def create_plan(slots, attempts=2, **kw):
        if state.plan_error:
            raise state.plan_error
        state.last_slots = slots
        return state.plan

    monkeypatch.setattr(llm, "extract_slots", extract)
    monkeypatch.setattr(llm, "fallback_reply", fallback)
    monkeypatch.setattr(planner, "create_plan", create_plan)
    return state
