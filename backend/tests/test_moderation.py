"""Moderators review reports and can take posts down or suspend accounts; nobody else can."""
import uuid

from tests.test_dm import person
from tests.test_social import jpeg_with_gps, media_dir  # noqa: F401


def make_admin(db, headers, client):
    from app.models.user import User
    me = client.get("/auth/me", headers=headers).json()
    db.get(User, uuid.UUID(me["id"])).is_admin = True
    db.flush()


def test_only_moderators_see_the_queue(client, db):
    h = person(client, "regular.joe")
    assert client.get("/admin/reports", headers=h).status_code == 404  # doesn't even admit it exists
    make_admin(db, h, client)
    assert client.get("/admin/reports", headers=h).status_code == 200


def test_report_then_hide_a_post(client, db, media_dir):  # noqa: F811
    poster = person(client, "rule.breaker")
    viewer = person(client, "good.citizen")
    mod = person(client, "the.mod")
    make_admin(db, mod, client)
    post = client.post("/social/posts", headers=poster, files=[("files", ("a.jpg", jpeg_with_gps(), "image/jpeg"))]).json()["post"]
    client.post("/social/reports", headers=viewer, json={"target_type": "post", "target_id": post["id"], "reason": "spam"})
    queue = client.get("/admin/reports", headers=mod).json()["reports"]
    assert queue[0]["owner"]["username"] == "rule.breaker" and queue[0]["preview"]["post_id"] == post["id"]
    assert client.post("/admin/reports/{}".format(queue[0]["id"]), headers=mod, json={"action": "hide"}).status_code == 200
    assert client.get("/social/posts/{}".format(post["id"]), headers=viewer).status_code == 404
    assert all(p["id"] != post["id"] for p in client.get("/social/explore", headers=viewer).json()["posts"])
    own = client.get("/social/posts/{}".format(post["id"]), headers=poster).json()["post"]
    assert own["hidden"] is True  # the author still sees it, marked as taken down
    assert client.get("/admin/reports", headers=mod).json()["reports"] == []
    done = client.get("/admin/reports?status=actioned", headers=mod).json()["reports"]
    assert done[0]["action"] == "hid_post"


def test_suspend_signs_out_hides_and_unfinds(client, db, media_dir):  # noqa: F811
    bad = person(client, "harasser.x")
    victim = person(client, "victim.y")
    mod = person(client, "mod.two")
    make_admin(db, mod, client)
    client.post("/social/posts", headers=bad, files=[("files", ("a.jpg", jpeg_with_gps(), "image/jpeg"))])
    assert client.post("/admin/users/harasser.x/suspend", headers=mod, json={"reason": "Harassment in messages."}).status_code == 200
    assert client.get("/auth/me", headers=bad).status_code == 401  # every session ended
    assert client.get("/social/search?q=harasser", headers=victim).json()["people"] == []
    assert client.post("/dm/conversations/direct", headers=victim, json={"username": "harasser.x"}).status_code == 404
    assert client.post("/admin/users/harasser.x/unsuspend", headers=mod).status_code == 200


def test_moderators_cannot_suspend_each_other(client, db):
    a = person(client, "mod.a")
    b = person(client, "mod.b")
    make_admin(db, a, client)
    make_admin(db, b, client)
    assert client.post("/admin/users/mod.b/suspend", headers=a, json={"reason": "testing it"}).status_code == 409
