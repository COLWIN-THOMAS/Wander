"""With REDIS_URL set, rate limits, plan progress and live events are shared by every server. These run
against a real local Redis when one is available (skipped otherwise)."""
import json
import time

import pytest

from app.services import limits, progress, shared_state
from app.services.realtime import CHANNEL, Hub

redis_lib = pytest.importorskip("redis")


@pytest.fixture()
def shared():
    r = redis_lib.Redis.from_url("redis://localhost:6379/15", decode_responses=True)
    try:
        r.ping()
    except Exception:
        pytest.skip("no local Redis")
    r.flushdb()
    shared_state.reset_for_tests(r)
    yield r
    r.flushdb()
    shared_state.reset_for_tests(None)


def test_rate_limits_are_shared(shared):
    for _ in range(3):
        limits.add("signup-h:1.2.3.4", 3600)
    assert limits.blocked("signup-h:1.2.3.4", 3, 3600)
    assert shared.zcard("rl:signup-h:1.2.3.4") == 3  # what any other server would read


def test_plan_progress_is_visible_from_any_server(shared):
    with progress.tracking("u:s"):
        progress.stage("writing", "Writing your days…")
        progress.day(1, "Jaipur", ["Amber Fort"])
        stored = json.loads(shared.get("progress:u:s"))
        assert stored["stage"] == "writing" and stored["days"][0]["places"] == ["Amber Fort"]
    assert progress.get("u:s")["done"] is True


def test_events_go_through_the_shared_channel(shared):
    sub = shared.pubsub(ignore_subscribe_messages=True)
    sub.subscribe(CHANNEL)
    time.sleep(0.1)
    Hub().publish(["user-b"], {"type": "message", "body": "hi"})
    msg = None
    for _ in range(20):
        msg = sub.get_message(timeout=0.2)
        if msg:
            break
    assert msg and json.loads(msg["data"]) == {"users": ["user-b"], "event": {"type": "message", "body": "hi"}}


def test_online_is_seen_by_every_server(shared):
    Hub().touch("user-c")
    assert Hub().online("user-c") is True  # a different Hub (server) with no local socket still knows
    assert Hub().online("nobody") is False
