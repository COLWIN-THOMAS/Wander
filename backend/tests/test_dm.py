"""Chat: requests, one chat per pair, unread/seen, blocks, groups, unsend, shared posts, limits and
live delivery over the WebSocket."""
import pytest

from app.routers import dm as dm_router
from app.services import dm
from tests.conftest import register
from tests.test_social import jpeg_with_gps, media_dir  # noqa: F401  (media fixture for shared posts)


def person(client, username, private=False):
    h, user = register(client)
    r = client.post("/social/profile", headers=h, json={"username": username, "display_name": username.split(".")[0].title(),
                                                         "adult_confirmed": True, "is_private": private})
    assert r.status_code == 201, r.text
    return h


def start(client, h, username):
    r = client.post("/dm/conversations/direct", headers=h, json={"username": username})
    assert r.status_code == 200, r.text
    return r.json()["conversation"]["id"]


def say(client, h, cid, body="Hello!"):
    r = client.post("/dm/conversations/{}/messages".format(cid), headers=h, json={"body": body})
    assert r.status_code == 201, r.text
    return r.json()["message"]


def box(client, h, which="active"):
    return client.get("/dm/conversations?box=" + which, headers=h).json()["conversations"]


class TestDirect:
    def test_a_stranger_lands_in_requests_until_accepted(self, client):
        a = person(client, "asha.goes")
        b = person(client, "bina.roams")
        cid = start(client, a, "bina.roams")
        assert box(client, b, "request") == []  # nothing until a message is actually sent
        assert client.get("/dm/unread", headers=b).json()["requests"] == 0
        say(client, a, cid, "Hi! Loved your Hampi post")
        assert box(client, b, "active") == [] and box(client, b, "request")[0]["last_message"] == "Hi! Loved your Hampi post"
        assert box(client, a, "active")[0]["last_message"] == "You: Hi! Loved your Hampi post"
        assert client.get("/dm/unread", headers=b).json()["requests"] == 1
        assert client.post("/dm/conversations/{}/accept".format(cid), headers=b).status_code == 200
        assert client.get("/dm/unread", headers=b).json()["requests"] == 0
        assert box(client, b, "active")[0]["id"] == cid and box(client, b, "request") == []

    def test_someone_you_follow_goes_straight_to_your_inbox_and_replying_accepts(self, client):
        a = person(client, "carl.trips")
        b = person(client, "dev.walks")
        client.post("/social/users/carl.trips/follow", headers=b)  # b follows a
        cid = start(client, a, "dev.walks")
        say(client, a, cid)
        assert box(client, b, "active")[0]["id"] == cid
        c = person(client, "esha.flies")
        cid2 = start(client, c, "dev.walks")
        say(client, c, cid2)
        assert box(client, b, "request")[0]["id"] == cid2
        say(client, b, cid2, "Hey!")  # replying accepts
        assert {x["id"] for x in box(client, b, "active")} == {cid, cid2}

    def test_one_conversation_per_pair(self, client):
        a = person(client, "first.one")
        person(client, "second.one")
        assert start(client, a, "second.one") == start(client, a, "@Second.One")

    def test_unread_and_seen(self, client):
        a = person(client, "reader.a")
        b = person(client, "writer.b")
        client.post("/social/users/writer.b/follow", headers=a)
        cid = start(client, b, "reader.a")
        say(client, b, cid, "one")
        say(client, b, cid, "two")
        assert box(client, a)[0]["unread"] == 2
        assert client.get("/dm/unread", headers=a).json()["unread_chats"] == 1
        client.post("/dm/conversations/{}/read".format(cid), headers=a)
        assert box(client, a)[0]["unread"] == 0
        seen = client.get("/dm/conversations/{}".format(cid), headers=b).json()["conversation"]["members"][0]
        assert seen["username"] == "reader.a" and seen["last_read_at"]
        page = client.get("/dm/conversations/{}/messages".format(cid), headers=a).json()
        assert [m["body"] for m in page["messages"]] == ["two", "one"] and page["messages"][0]["is_mine"] is False

    def test_deleted_chat_comes_back_with_a_new_message(self, client):
        a = person(client, "leaver.a")
        b = person(client, "sender.b")
        client.post("/social/users/sender.b/follow", headers=a)
        cid = start(client, b, "leaver.a")
        say(client, b, cid)
        client.delete("/dm/conversations/{}".format(cid), headers=a)
        assert box(client, a) == []
        say(client, b, cid, "Still there?")
        assert box(client, a)[0]["last_message"] == "Still there?"

    def test_unsend_only_your_own(self, client):
        a = person(client, "oops.a")
        b = person(client, "other.b")
        cid = start(client, a, "other.b")
        m = say(client, a, cid, "wrong chat")
        assert client.delete("/dm/messages/{}".format(m["id"]), headers=b).status_code == 404
        assert client.delete("/dm/messages/{}".format(m["id"]), headers=a).status_code == 200
        msg = client.get("/dm/conversations/{}/messages".format(cid), headers=a).json()["messages"][0]
        assert msg["unsent"] is True and msg["body"] is None
        assert box(client, a)[0]["last_message"] == "You: Message unsent"

    def test_message_rate_limit(self, client, monkeypatch):
        monkeypatch.setitem(dm.LIMITS, "messages_per_minute", 2)
        a = person(client, "fast.typer")
        person(client, "calm.reader")
        cid = start(client, a, "calm.reader")
        say(client, a, cid)
        say(client, a, cid)
        assert client.post("/dm/conversations/{}/messages".format(cid), headers=a, json={"body": "3"}).status_code == 429

    def test_needs_a_profile_and_a_real_message(self, client, auth):
        person(client, "someone.real")
        assert client.post("/dm/conversations/direct", headers=auth.headers, json={"username": "someone.real"}).status_code == 409
        a = person(client, "empty.msg")
        cid = start(client, a, "someone.real")
        assert client.post("/dm/conversations/{}/messages".format(cid), headers=a, json={"body": "   "}).status_code == 422


class TestSafety:
    def test_blocks_stop_chats_both_ways(self, client):
        a = person(client, "blocker.x")
        b = person(client, "blocked.x")
        cid = start(client, b, "blocker.x")
        say(client, b, cid)
        client.post("/social/users/blocked.x/block", headers=a)
        assert client.post("/dm/conversations/{}/messages".format(cid), headers=b, json={"body": "hi?"}).status_code == 403
        assert client.post("/dm/conversations/direct", headers=b, json={"username": "blocker.x"}).status_code == 404
        assert box(client, a, "request") == [] and box(client, b) == []

    def test_outsiders_cannot_read_a_conversation(self, client):
        a = person(client, "inside.a")
        person(client, "inside.b")
        out = person(client, "outside.c")
        cid = start(client, a, "inside.b")
        say(client, a, cid)
        assert client.get("/dm/conversations/{}/messages".format(cid), headers=out).status_code == 404
        assert client.post("/dm/conversations/{}/messages".format(cid), headers=out, json={"body": "hi"}).status_code == 404

    def test_sharing_a_private_post_you_cant_see_is_refused(self, client):
        owner = person(client, "private.poster", private=True)
        post = client.post("/social/posts", headers=owner, files=[("files", ("a.jpg", jpeg_with_gps(), "image/jpeg"))]).json()["post"]
        a = person(client, "sharer.a")
        person(client, "friend.b")
        cid = start(client, a, "friend.b")
        assert client.post("/dm/conversations/{}/messages".format(cid), headers=a, json={"post_id": post["id"]}).status_code == 404
        public = person(client, "public.poster")
        p2 = client.post("/social/posts", headers=public, files=[("files", ("b.jpg", jpeg_with_gps(), "image/jpeg"))]).json()["post"]
        m = client.post("/dm/conversations/{}/messages".format(cid), headers=a, json={"post_id": p2["id"]}).json()["message"]
        assert m["post"]["author"]["username"] == "public.poster" and m["post"]["thumb_url"]


class TestGroups:
    def test_group_invites_rename_and_leave(self, client):
        owner = person(client, "trip.leader")
        friend = person(client, "close.friend")
        stranger = person(client, "new.face")
        client.post("/social/users/trip.leader/follow", headers=friend)
        r = client.post("/dm/conversations/group", headers=owner, json={"usernames": ["close.friend", "new.face"], "title": "Goa crew"})
        assert r.status_code == 201
        cid = r.json()["conversation"]["id"]
        say(client, owner, cid, "Flights booked?")
        assert box(client, friend)[0]["title"] == "Goa crew"
        assert box(client, stranger, "request")[0]["id"] == cid  # invited by someone they don't follow
        client.patch("/dm/conversations/{}".format(cid), headers=friend, json={"title": "Goa crew 🌴"})
        assert client.get("/dm/conversations/{}".format(cid), headers=owner).json()["conversation"]["title"] == "Goa crew 🌴"
        client.delete("/dm/conversations/{}".format(cid), headers=friend)
        assert client.get("/dm/conversations/{}/messages".format(cid), headers=friend).status_code == 404
        late = person(client, "late.joiner")
        client.post("/social/users/trip.leader/follow", headers=late)
        client.post("/dm/conversations/{}/members".format(cid), headers=owner, json={"usernames": ["late.joiner"]})
        assert client.get("/dm/conversations/{}/messages".format(cid), headers=late).json()["messages"] == []  # no history from before joining

    def test_group_size_limit(self, client, monkeypatch):
        monkeypatch.setattr(dm, "MAX_GROUP", 2)
        owner = person(client, "big.group")
        person(client, "m.one")
        person(client, "m.two")
        r = client.post("/dm/conversations/group", headers=owner, json={"usernames": ["m.one", "m.two"]})
        assert r.status_code == 422


class TestLive:
    def test_messages_and_typing_arrive_over_the_socket(self, client, db, monkeypatch):
        monkeypatch.setattr(dm_router, "_typing_targets", lambda uid, cid: dm.member_ids_for_typing(db, uid, cid))
        from app.deps import user_for_token
        monkeypatch.setattr(dm_router, "_user_for", lambda token: getattr(user_for_token(db, token), "id", None))
        a = person(client, "live.a")
        b = person(client, "live.b")
        client.post("/social/users/live.a/follow", headers=b)
        cid = start(client, a, "live.b")
        token_b = b["Authorization"].split(" ", 1)[1]
        token_a = a["Authorization"].split(" ", 1)[1]
        with client.websocket_connect("/dm/ws") as ws_b, client.websocket_connect("/dm/ws") as ws_a:
            for ws, tok in ((ws_b, token_b), (ws_a, token_a)):
                ws.send_json({"type": "auth", "token": tok})
                assert ws.receive_json()["type"] == "ready"
            ws_b.send_json({"type": "ping"})
            assert ws_b.receive_json()["type"] == "pong"
            say(client, a, cid, "Are you at the station?")
            event = ws_b.receive_json()
            assert event["type"] == "message" and event["message"]["body"] == "Are you at the station?" and event["message"]["is_mine"] is False
            ws_b.send_json({"type": "typing", "conversation_id": cid})
            got = ws_a.receive_json()
            while got["type"] == "message":  # a's own copy of the message comes first
                got = ws_a.receive_json()
            assert got["type"] == "typing" and got["conversation_id"] == cid

    def test_bad_token_is_refused(self, client, db, monkeypatch):
        from app.deps import user_for_token
        monkeypatch.setattr(dm_router, "_user_for", lambda token: getattr(user_for_token(db, token), "id", None))
        with pytest.raises(Exception):
            with client.websocket_connect("/dm/ws") as ws:
                ws.send_json({"type": "auth", "token": "nonsense"})
                ws.receive_json()
