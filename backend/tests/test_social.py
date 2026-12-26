"""The travel community: profiles, privacy, follows, blocks, posts (photos and videos), feed, likes,
comments, reports and limits. Media is written to a temporary folder and processed for real."""
import io
import subprocess
import uuid

import imageio_ffmpeg
import pytest
from PIL import Image

from app import config
from app.services import media_store, social
from tests.conftest import register


@pytest.fixture(autouse=True)
def media_dir(tmp_path, monkeypatch, db):
    monkeypatch.setattr(config, "MEDIA_ROOT", str(tmp_path))
    monkeypatch.setattr(media_store, "_store", None)
    monkeypatch.setattr(social, "run_in_background", lambda fn, *a: fn(*a))  # process videos inline
    monkeypatch.setattr(social, "worker_session", lambda: (db, False))  # ...on the test's own session
    return tmp_path


def make_profile(client, username, private=False):
    h, _ = register(client)
    r = client.post("/social/profile", headers=h, json={"username": username, "display_name": username.title(),
                                                         "adult_confirmed": True, "is_private": private})
    assert r.status_code == 201, r.text
    return h


def jpeg_with_gps(size=(1200, 800)) -> bytes:
    im = Image.new("RGB", size, (30, 120, 200))
    exif = im.getexif()
    exif[0x0112] = 1
    gps = exif.get_ifd(0x8825)
    gps[2] = (19.0, 4.0, 30.0)  # GPSLatitude
    gps[1] = "N"
    b = io.BytesIO()
    im.save(b, "JPEG", exif=exif)
    return b.getvalue()


def post_photo(client, h, caption="Sunset at Pangong", n=1):
    files = [("files", ("p{}.jpg".format(i), jpeg_with_gps(), "image/jpeg")) for i in range(n)]
    r = client.post("/social/posts", headers=h, files=files, data={"caption": caption, "place": "Pangong, Ladakh"})
    assert r.status_code == 201, r.text
    return r.json()["post"]


def media_file(media_dir, url):
    return media_dir / url.split("/media/", 1)[1]


class TestProfiles:
    def test_create_needs_18_plus_and_a_valid_free_username(self, client, auth):
        bad = {"display_name": "A", "adult_confirmed": True}
        assert client.post("/social/profile", headers=auth.headers, json={**bad, "username": "ab"}).status_code == 422
        assert client.post("/social/profile", headers=auth.headers, json={**bad, "username": "admin"}).status_code == 422
        assert client.post("/social/profile", headers=auth.headers, json={**bad, "username": "a..b"}).status_code == 422
        assert client.post("/social/profile", headers=auth.headers, json={**bad, "username": "riya.goes", "adult_confirmed": False}).status_code == 422
        r = client.post("/social/profile", headers=auth.headers, json={**bad, "username": "@Riya.Goes"})
        assert r.status_code == 201 and r.json()["profile"]["username"] == "riya.goes"
        other, _ = register(client)
        assert client.post("/social/profile", headers=other, json={**bad, "username": "RIYA.GOES"}).status_code == 409
        assert client.get("/social/usernames/riya.goes", headers=other).json()["available"] is False

    def test_me_suggests_a_username_before_a_profile_exists(self, client, auth):
        body = client.get("/social/me", headers=auth.headers).json()
        assert body["profile"] is None and social.USERNAME_RE.match(body["suggested_username"])

    def test_edit_profile_and_travel_styles_are_cleaned(self, client):
        h = make_profile(client, "kabir.walks")
        r = client.patch("/social/profile", headers=h, json={"bio": "Chai and mountains", "travel_styles": ["Foodie", "nonsense", "mountains"]})
        assert r.json()["profile"]["travel_styles"] == ["foodie", "mountains"]

    def test_avatar_is_processed(self, client, media_dir):
        h = make_profile(client, "ava.fan")
        r = client.put("/social/profile/avatar", headers=h, files={"file": ("a.jpg", jpeg_with_gps(), "image/jpeg")})
        url = r.json()["profile"]["avatar_url"]
        assert url.endswith(".webp") and media_file(media_dir, url).exists()


class TestPrivacy:
    def test_photos_lose_their_gps_location(self, client, media_dir):
        h = make_profile(client, "gps.test")
        post = post_photo(client, h)
        saved = Image.open(media_file(media_dir, post["media"][0]["url"]))
        assert saved.format == "WEBP" and not saved.getexif() and not saved.info.get("exif")
        assert client.get(post["media"][0]["url"]).status_code == 200  # served by the API

    def test_private_profile_posts_need_an_accepted_follow(self, client):
        owner = make_profile(client, "secret.trips", private=True)
        post = post_photo(client, owner)
        fan = make_profile(client, "curious.cat")
        assert client.get("/social/users/secret.trips/posts", headers=fan).status_code == 403
        assert client.get("/social/posts/{}".format(post["id"]), headers=fan).status_code == 404
        assert client.post("/social/users/secret.trips/follow", headers=fan).json()["follow_status"] == "pending"
        assert [p["username"] for p in client.get("/social/follow-requests", headers=owner).json()["people"]] == ["curious.cat"]
        assert client.post("/social/follow-requests/curious.cat", headers=owner).status_code == 200
        assert client.get("/social/users/secret.trips/posts", headers=fan).json()["posts"][0]["id"] == post["id"]
        assert client.get("/social/feed", headers=fan).json()["posts"][0]["id"] == post["id"]

    def test_going_public_accepts_waiting_requests(self, client):
        owner = make_profile(client, "shy.one", private=True)
        fan = make_profile(client, "waiting.fan")
        client.post("/social/users/shy.one/follow", headers=fan)
        client.patch("/social/profile", headers=owner, json={"is_private": False})
        assert client.get("/social/users/shy.one", headers=fan).json()["profile"]["follow_status"] == "accepted"

    def test_block_hides_everything_both_ways(self, client):
        a = make_profile(client, "blocker.b")
        b = make_profile(client, "blocked.b")
        client.post("/social/users/blocker.b/follow", headers=b)
        client.post("/social/users/blocked.b/follow", headers=a)
        post = post_photo(client, a)
        client.post("/social/posts/{}/comments".format(post["id"]), headers=b, json={"body": "Nice!"})
        assert client.post("/social/users/blocked.b/block", headers=a).status_code == 200
        assert client.get("/social/users/blocker.b", headers=b).status_code == 404
        assert client.get("/social/users/blocked.b", headers=a).status_code == 404
        assert client.get("/social/search?q=blocker", headers=b).json()["people"] == []
        assert client.post("/social/users/blocker.b/follow", headers=b).status_code == 404
        assert client.get("/social/posts/{}/comments".format(post["id"]), headers=a).json()["comments"] == []
        assert client.get("/social/users/blocker.b", headers=make_profile(client, "bystander")).json()["profile"]["counts"]["followers"] == 0
        client.delete("/social/users/blocked.b/block", headers=a)
        assert client.get("/social/users/blocker.b", headers=b).status_code == 200


class TestFollows:
    def test_public_follow_unfollow_and_remove_follower(self, client):
        star = make_profile(client, "open.road")
        fan = make_profile(client, "road.fan")
        assert client.post("/social/users/open.road/follow", headers=fan).json()["follow_status"] == "accepted"
        view = client.get("/social/users/road.fan", headers=star).json()["profile"]
        assert view["follows_you"] is True
        assert [p["username"] for p in client.get("/social/users/open.road/followers", headers=fan).json()["people"]] == ["road.fan"]
        client.delete("/social/followers/road.fan", headers=star)
        assert client.get("/social/users/open.road", headers=fan).json()["profile"]["follow_status"] is None
        assert client.post("/social/users/road.fan/follow", headers=fan).status_code == 422  # not yourself

    def test_declined_request_disappears(self, client):
        owner = make_profile(client, "closed.door", private=True)
        fan = make_profile(client, "knock.knock")
        client.post("/social/users/closed.door/follow", headers=fan)
        assert client.delete("/social/follow-requests/knock.knock", headers=owner).status_code == 200
        assert client.get("/social/follow-requests", headers=owner).json()["people"] == []

    def test_search_finds_by_username_or_name(self, client):
        h = make_profile(client, "meera.sails")
        assert [p["username"] for p in client.get("/social/search?q=mee", headers=h).json()["people"]] == ["meera.sails"]
        assert client.get("/social/search?q=Meera", headers=h).json()["people"][0]["username"] == "meera.sails"
        assert client.get("/social/search?q=%25", headers=h).json()["people"] == []  # wildcards are literal


class TestPosts:
    def test_feed_explore_and_profile_grid(self, client):
        a = make_profile(client, "poster.one")
        b = make_profile(client, "watcher.two")
        hidden = make_profile(client, "private.three", private=True)
        post_photo(client, hidden)
        mine = post_photo(client, a, caption="Hawa Mahal at 7am", n=3)
        assert len(mine["media"]) == 3 and mine["media"][0]["width"] <= 1440
        assert client.get("/social/feed", headers=b).json()["posts"] == []  # not following yet
        client.post("/social/users/poster.one/follow", headers=b)
        assert client.get("/social/feed", headers=b).json()["posts"][0]["caption"] == "Hawa Mahal at 7am"
        explore_ids = [p["author"]["username"] for p in client.get("/social/explore", headers=b).json()["posts"]]
        assert "poster.one" in explore_ids and "private.three" not in explore_ids
        assert client.get("/social/users/poster.one", headers=b).json()["profile"]["counts"]["posts"] == 1

    def test_pagination_has_no_gaps_or_repeats(self, client, monkeypatch):
        h = make_profile(client, "many.posts")
        made = [post_photo(client, h, caption=str(i))["id"] for i in range(5)]
        real = social.profile_posts
        monkeypatch.setattr(social, "profile_posts", lambda db, v, p, c, limit=2: real(db, v, p, c, limit))  # 2 per page
        seen, cursor = [], None
        while True:
            page = client.get("/social/users/many.posts/posts" + ("?cursor=" + cursor if cursor else ""), headers=h).json()
            seen += [p["id"] for p in page["posts"]]
            cursor = page["next_cursor"]
            if not cursor:
                break
        assert sorted(seen) == sorted(made) and len(seen) == len(set(seen))

    def test_likes_and_comments(self, client):
        a = make_profile(client, "liked.one")
        b = make_profile(client, "liker.two")
        c = make_profile(client, "random.three")
        post = post_photo(client, a)
        pid = post["id"]
        assert client.post("/social/posts/{}/like".format(pid), headers=b).json() == {"liked_by_me": True, "like_count": 1}
        assert client.post("/social/posts/{}/like".format(pid), headers=b).json()["like_count"] == 1  # idempotent
        assert client.delete("/social/posts/{}/like".format(pid), headers=b).json()["like_count"] == 0
        com = client.post("/social/posts/{}/comments".format(pid), headers=b, json={"body": "Take me there"}).json()["comment"]
        assert client.delete("/social/comments/{}".format(com["id"]), headers=c).status_code == 404  # not theirs
        assert client.delete("/social/comments/{}".format(com["id"]), headers=a).status_code == 200  # post owner can
        assert client.get("/social/posts/{}".format(pid), headers=b).json()["post"]["comment_count"] == 0

    def test_delete_post_removes_its_files(self, client, media_dir):
        h = make_profile(client, "tidy.one")
        post = post_photo(client, h)
        f = media_file(media_dir, post["media"][0]["url"])
        assert f.exists()
        assert client.delete("/social/posts/{}".format(post["id"]), headers=make_profile(client, "not.owner")).status_code == 404
        assert client.delete("/social/posts/{}".format(post["id"]), headers=h).status_code == 200
        assert not f.exists()

    def test_bad_uploads_are_refused_cleanly(self, client):
        h = make_profile(client, "careful.one")
        r = client.post("/social/posts", headers=h, files=[("files", ("x.jpg", b"not really a jpeg", "image/jpeg"))])
        assert r.status_code == 422 and "photo" in r.json()["detail"]
        r = client.post("/social/posts", headers=h, files=[("files", ("x.pdf", b"%PDF", "application/pdf"))])
        assert r.status_code == 422
        assert client.get("/social/users/careful.one", headers=h).json()["profile"]["counts"]["posts"] == 0

    def test_posting_needs_a_profile_and_respects_the_daily_limit(self, client, auth, monkeypatch):
        r = client.post("/social/posts", headers=auth.headers, files=[("files", ("a.jpg", jpeg_with_gps(), "image/jpeg"))])
        assert r.status_code == 409
        monkeypatch.setitem(social.LIMITS, "posts_per_day", 1)
        h = make_profile(client, "limited.one")
        post_photo(client, h)
        r = client.post("/social/posts", headers=h, files=[("files", ("a.jpg", jpeg_with_gps(), "image/jpeg"))])
        assert r.status_code == 429

    def test_video_is_converted_and_its_location_removed(self, client, media_dir, tmp_path):
        src = tmp_path / "in.mov"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=24",
                        "-t", "2", "-metadata", "location=+19.0760+072.8777/", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)], check=True)
        h = make_profile(client, "video.maker")
        r = client.post("/social/posts", headers=h, files=[("files", ("clip.mov", src.read_bytes(), "video/quicktime"))])
        assert r.status_code == 201
        post = client.get("/social/posts/{}".format(r.json()["post"]["id"]), headers=h).json()["post"]
        m = post["media"][0]
        assert post["status"] == "ready" and m["kind"] == "video" and m["url"].endswith(".mp4") and m["thumb_url"]
        assert 1.5 < m["duration"] < 2.5
        info = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(media_file(media_dir, m["url"]))], capture_output=True, text=True).stderr
        assert "location" not in info and "+19.0760" not in info

    def test_too_long_video_marks_the_post_failed(self, client, tmp_path, monkeypatch):
        monkeypatch.setattr(social.mp, "MAX_VIDEO_SECONDS", 1)
        src = tmp_path / "long.mp4"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10",
                        "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)], check=True)
        h = make_profile(client, "long.video")
        pid = client.post("/social/posts", headers=h, files=[("files", ("long.mp4", src.read_bytes(), "video/mp4"))]).json()["post"]["id"]
        assert client.get("/social/posts/{}".format(pid), headers=h).json()["post"]["status"] == "failed"
        other = make_profile(client, "cant.see")
        assert client.get("/social/posts/{}".format(pid), headers=other).status_code == 404


class TestSafety:
    def test_reports(self, client):
        h = make_profile(client, "reporter.one")
        make_profile(client, "spammy.one")
        assert client.post("/social/reports", headers=h, json={"target_type": "user", "username": "spammy.one", "reason": "spam"}).status_code == 201
        assert client.post("/social/reports", headers=h, json={"target_type": "user", "username": "spammy.one", "reason": "because"}).status_code == 422
        assert client.post("/social/reports", headers=h, json={"target_type": "post", "reason": "spam"}).status_code == 422

    def test_media_keys_cannot_escape_the_media_folder(self, media_dir):
        store = media_store.LocalMediaStore(str(media_dir))
        with pytest.raises(ValueError):
            store.put("../../etc/evil", b"x", "text/plain")
