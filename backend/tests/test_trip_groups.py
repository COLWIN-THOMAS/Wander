"""Trip groups: a trip's group chat whose active members can open the plan together."""
from tests.test_dm import box, person, say


def profile_for(client, auth, username="planner.p"):
    r = client.post("/social/profile", headers=auth.headers, json={"username": username, "display_name": "Planner", "adult_confirmed": True})
    assert r.status_code == 201, r.text


def invite(client, auth, trip, *usernames):
    return client.post("/trips/{}/group".format(trip.id), headers=auth.headers, json={"usernames": list(usernames)})


def plan(client, h, cid):
    return client.get("/dm/conversations/{}/trip".format(cid), headers=h)


class TestTripGroups:
    def test_members_see_the_plan_with_costs_but_requests_and_outsiders_dont(self, client, auth, trip):
        profile_for(client, auth)
        friend = person(client, "goa.friend")
        stranger = person(client, "goa.stranger")
        outsider = person(client, "not.invited")
        client.post("/social/users/planner.p/follow", headers=friend)  # friend follows the planner
        r = invite(client, auth, trip, "goa.friend", "goa.stranger")
        assert r.status_code == 200, r.text
        conv = r.json()["conversation"]
        cid = conv["id"]
        assert conv["title"] == "Goa trip" and conv["trip"]["is_planner"] is True and conv["trip"]["trip_id"] == trip.id

        got = plan(client, friend, cid)
        assert got.status_code == 200
        t = got.json()["trip"]
        assert t["destination"] == "Goa" and len(t["days"]) == 2 and t["estimated_total"] > 0 and t["per_person"] > 0
        assert got.json()["conversation"]["trip"]["trip_id"] is None  # members don't get the editable trip id

        assert plan(client, stranger, cid).status_code == 404  # still in Requests: accept first
        client.post("/dm/conversations/{}/accept".format(cid), headers=stranger)
        assert plan(client, stranger, cid).status_code == 200
        assert plan(client, outsider, cid).status_code == 404
        assert client.get("/trips/{}".format(trip.id), headers=friend).status_code == 404  # can't edit the trip

    def test_one_group_per_trip_and_leaving_or_removal_ends_access(self, client, auth, trip):
        profile_for(client, auth)
        a = person(client, "trip.a")
        b = person(client, "trip.b")
        for h in (a, b):
            client.post("/social/users/planner.p/follow", headers=h)
        cid = invite(client, auth, trip, "trip.a").json()["conversation"]["id"]
        assert invite(client, auth, trip, "trip.b").json()["conversation"]["id"] == cid
        summary = client.get("/trips/{}/group".format(trip.id), headers=auth.headers).json()["group"]
        assert summary["id"] == cid and summary["in_chat"] and {m["username"] for m in summary["members"]} == {"trip.a", "trip.b"}

        client.delete("/dm/conversations/{}".format(cid), headers=a)  # a leaves
        assert plan(client, a, cid).status_code == 404
        r = client.delete("/dm/conversations/{}/members/trip.b".format(cid), headers=auth.headers)  # planner removes b
        assert r.status_code == 200 and plan(client, b, cid).status_code == 404
        assert box(client, b) == [] or all(c["id"] != cid for c in box(client, b))

    def test_only_the_planner_adds_people_or_removes_them(self, client, auth, trip):
        profile_for(client, auth)
        a = person(client, "member.a")
        person(client, "friend.of.a")
        client.post("/social/users/planner.p/follow", headers=a)
        cid = invite(client, auth, trip, "member.a").json()["conversation"]["id"]
        r = client.post("/dm/conversations/{}/members".format(cid), headers=a, json={"usernames": ["friend.of.a"]})
        assert r.status_code == 403
        assert client.delete("/dm/conversations/{}/members/planner.p".format(cid), headers=a).status_code == 403

    def test_planner_who_left_comes_back_and_chat_works(self, client, auth, trip):
        profile_for(client, auth)
        a = person(client, "chatty.a")
        client.post("/social/users/planner.p/follow", headers=a)
        cid = invite(client, auth, trip, "chatty.a").json()["conversation"]["id"]
        say(client, a, cid, "Booked my train!")
        client.delete("/dm/conversations/{}".format(cid), headers=auth.headers)
        assert client.get("/trips/{}/group".format(trip.id), headers=auth.headers).json()["group"]["in_chat"] is False
        assert invite(client, auth, trip).status_code == 200  # reopen with nobody new
        assert client.get("/trips/{}/group".format(trip.id), headers=auth.headers).json()["group"]["in_chat"] is True
        assert [c["is_trip"] for c in box(client, a)] == [True]

    def test_needs_people_and_a_profile_and_stays_private(self, client, auth, trip):
        assert invite(client, auth, trip, "anyone").status_code == 409  # no traveller profile yet
        profile_for(client, auth)
        assert invite(client, auth, trip).status_code == 422  # nobody to add
        assert invite(client, auth, trip, "does.not.exist").status_code == 422
        other = person(client, "someone.else")
        assert client.post("/trips/{}/group".format(trip.id), headers=other, json={"usernames": ["planner.p"]}).status_code == 404

    def test_share_link_still_hides_money(self, client, auth, trip):
        token = client.post("/trips/{}/share".format(trip.id), headers=auth.headers).json()["token"]
        t = client.get("/public/trips/" + token).json()
        assert t["estimated_total"] is None and t["per_person"] is None
