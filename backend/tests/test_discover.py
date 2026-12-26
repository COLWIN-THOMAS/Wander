"""Travel buddies: only opted-in trips are found, only safe details are shown, blocks hide people."""
from datetime import date, timedelta

from tests.test_dm import person

# dates relative to today, so the tests never age out: a month two months ahead, and dates inside it
SOON = (date.today().replace(day=1) + timedelta(days=62)).replace(day=1)
MONTH = SOON.strftime("%Y-%m")


def on(day: int, months_later: int = 0) -> str:
    d = SOON
    for _ in range(months_later):
        d = (d + timedelta(days=32)).replace(day=1)
    return d.replace(day=day).isoformat()


def trip_for(client, h, dest="Goa", start=None, days=4, open_=True):
    start = start or on(20)
    r = client.post("/trips", headers=h, json={"destination": dest, "budget_total": 25000, "days_count": days})
    tid = r.json()["id"]
    client.put("/trips/{}/dates".format(tid), headers=h, json={"start_date": start})
    if open_:
        assert client.put("/trips/{}/buddies".format(tid), headers=h, json={"open": True}).status_code == 200
    return tid


def test_find_people_going_where_and_when_you_are(client):
    me = person(client, "me.goa")
    a = person(client, "asha.goa")
    b = person(client, "ben.goa")
    c = person(client, "cara.goa")
    trip_for(client, a, "Goa", on(24))
    trip_for(client, b, "North Goa", on(15, 1))
    trip_for(client, c, "Goa", on(22), open_=False)  # didn't opt in
    dec = client.get("/social/discover?place=goa&month={}".format(MONTH), headers=me).json()["people"]
    assert [p["person"]["username"] for p in dec] == ["asha.goa"]
    card = dec[0]
    assert card["trip"]["destination"] == "Goa" and card["trip"]["start_date"] == on(24)
    assert "budget" not in str(card) and "budget_total" not in str(card)  # never the money
    anytime = {p["person"]["username"] for p in client.get("/social/discover?place=goa", headers=me).json()["people"]}
    assert anytime == {"asha.goa", "ben.goa"}


def test_people_around_my_trip_dates(client):
    me = person(client, "trip.owner")
    near = person(client, "near.dates")
    far = person(client, "far.dates")
    mine = trip_for(client, me, "Jaipur", on(10), 3, open_=False)
    trip_for(client, near, "Jaipur", on(15))
    trip_for(client, far, "Jaipur", on(1, 3))
    got = client.get("/trips/{}/buddies".format(mine), headers=me).json()
    assert [p["person"]["username"] for p in got["people"]] == ["near.dates"] and got["open_to_buddies"] is False


def test_blocked_and_opted_out_people_disappear(client):
    me = person(client, "me.two")
    other = person(client, "other.two")
    from datetime import date, timedelta
    tid = trip_for(client, other, "Manali", (date.today() + timedelta(days=30)).isoformat())  # always upcoming
    assert client.get("/social/discover?place=manali", headers=me).json()["people"]
    client.post("/social/users/other.two/block", headers=me)
    assert client.get("/social/discover?place=manali", headers=me).json()["people"] == []
    client.delete("/social/users/other.two/block", headers=me)
    client.put("/trips/{}/buddies".format(tid), headers=other, json={"open": False})
    assert client.get("/social/discover?place=manali", headers=me).json()["people"] == []
