"""Notifications for likes, comments, follows and invites - no self-notifications, nothing from blocked
people, no pile-up from like/unlike, and a live push after each one."""
from tests.test_dm import person
from tests.test_social import jpeg_with_gps, media_dir  # noqa: F401


def notes(client, h):
    return client.get("/notifications", headers=h).json()["notifications"]


def post_by(client, h):
    return client.post("/social/posts", headers=h, files=[("files", ("a.jpg", jpeg_with_gps(), "image/jpeg"))]).json()["post"]


def test_likes_and_comments(client, media_dir, monkeypatch):  # noqa: F811
    from app.services import realtime
    pushed = []
    monkeypatch.setattr(realtime.hub, "publish", lambda users, event: pushed.append((set(users), event["type"])))
    owner = person(client, "photo.owner")
    fan = person(client, "big.fan")
    post = post_by(client, owner)
    for _ in range(3):  # like, unlike, like again
        client.post("/social/posts/{}/like".format(post["id"]), headers=fan)
        client.delete("/social/posts/{}/like".format(post["id"]), headers=fan)
    client.post("/social/posts/{}/like".format(post["id"]), headers=fan)
    client.post("/social/posts/{}/like".format(post["id"]), headers=owner)  # own like: nothing
    client.post("/social/posts/{}/comments".format(post["id"]), headers=fan, json={"body": "Where is this?!"})
    got = notes(client, owner)
    assert [n["kind"] for n in got] == ["comment", "like"]  # one like, not three
    assert got[0]["text"] == "Where is this?!" and got[0]["actor"]["username"] == "big.fan" and got[0]["post_id"] == post["id"]
    assert client.get("/notifications/unread", headers=owner).json()["unread"] == 2
    assert any(event == "notification" for users, event in pushed)
    client.post("/notifications/read", headers=owner)
    assert client.get("/notifications/unread", headers=owner).json()["unread"] == 0


def test_follows_and_private_requests(client):
    public = person(client, "open.book")
    private = person(client, "closed.book", private=True)
    a = person(client, "follower.a")
    client.post("/social/users/open.book/follow", headers=a)
    assert notes(client, public)[0]["kind"] == "follow"
    client.post("/social/users/closed.book/follow", headers=a)
    assert notes(client, private)[0]["kind"] == "follow_request"
    client.post("/social/follow-requests/follower.a", headers=private)
    assert notes(client, a)[0]["kind"] == "follow_accepted"
    assert notes(client, private) == []  # the answered request leaves the list
    client.delete("/social/users/open.book/follow", headers=a)
    assert notes(client, public) == []


def test_blocked_people_cannot_notify(client, media_dir):  # noqa: F811
    owner = person(client, "blocker.n")
    troll = person(client, "troll.n")
    post = post_by(client, owner)
    client.post("/social/users/troll.n/block", headers=owner)
    client.post("/social/users/blocker.n/follow", headers=troll)
    assert notes(client, owner) == []


def test_group_and_trip_invites(client, auth, trip):
    client.post("/social/profile", headers=auth.headers, json={"username": "trip.host", "display_name": "Host", "adult_confirmed": True})
    friend = person(client, "invited.friend")
    client.post("/trips/{}/group".format(trip.id), headers=auth.headers, json={"usernames": ["invited.friend"]})
    n = notes(client, friend)[0]
    assert n["kind"] == "trip_invite" and n["text"] == "Goa trip" and n["conversation_id"]
