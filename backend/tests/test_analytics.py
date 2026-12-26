"""First-party product numbers: events are recorded where things happen, browsers can report only a few
allowed ones, and moderators see the funnel, destinations and AI cost per plan."""
import uuid

from tests.test_moderation import make_admin


def test_the_funnel_and_plan_numbers(client, db, fake_llm, ai_meter):
    from app.services import usage
    h = client.post("/auth/register", json={"email": "metric@example.com", "password": "password123", "accept_terms": True}).json()
    headers = {"Authorization": "Bearer " + h["access_token"]}
    client.post("/social/profile", headers=headers, json={"username": "metric.user", "display_name": "M", "adult_confirmed": True})
    r = client.post("/chat/quick", headers=headers, json={"session_id": str(uuid.uuid4()), "destination": "Goa", "budget_total": 20000, "days_count": 3})
    trip_id = r.json()["trip_id"]
    client.get("/trips/{}".format(trip_id), headers=headers)
    client.post("/chat/quick", headers=headers, json={"session_id": str(uuid.uuid4()), "destination": "Goa", "budget_total": 900, "days_count": 3})
    item = client.get("/itinerary/{}".format(trip_id), headers=headers).json()["days"][0]["items"][1]
    assert client.post("/itinerary/{}/items/{}/price-report".format(trip_id, item["id"]), headers=headers, json={"actual": 450}).status_code == 202
    assert client.post("/events", headers=headers, json={"name": "booking_clicked", "props": {"site": "booking"}}).json()["ok"]
    assert client.post("/events", headers=headers, json={"name": "made_up_event"}).json()["ok"] is False
    make_admin(db, headers, client)
    m = client.get("/admin/metrics", headers=headers).json()
    assert m["funnel"]["signed_up"] >= 1 and m["funnel"]["made_a_plan"] >= 1
    assert m["plans"]["created"] >= 1 and m["plans"]["failure_reasons"].get("too_tight") == 1
    assert ["Goa", 1] in m["top_destinations"] or ("Goa", 1) in [tuple(x) for x in m["top_destinations"]]
    assert m["engagement"]["trip_opened"] >= 1 and m["engagement"]["booking_clicked"] == 1
    assert m["price_reports"][0]["actual"] == 450 and "email" not in str(m)


def test_metrics_are_for_moderators_only(client, auth):
    assert client.get("/admin/metrics", headers=auth.headers).status_code == 404
