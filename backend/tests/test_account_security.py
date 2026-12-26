"""Sign-in security: the httpOnly session cookie, cross-site request protection, signing out everywhere,
password change and reset, email verification, suspended accounts, and the chat socket's origin check."""
import re

import pytest

from app import config
from app.services import email
from tests.conftest import register


def last_link(path):
    link = next(m["link"] for m in reversed(email.outbox) if path in m["link"])
    return re.search(r"token=([\w-]+)", link).group(1)


def signup(client, address="cookie@example.com", password="password123"):
    r = client.post("/auth/register", json={"email": address, "password": password, "accept_terms": True})
    assert r.status_code == 201, r.text
    return r


@pytest.fixture()
def client(db):
    """Like the shared client, but over https - the session cookie is Secure, as in production."""
    from fastapi.testclient import TestClient
    from app.database import get_db
    from app.main import app
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app, base_url="https://testserver") as c:
        yield c
    app.dependency_overrides.clear()


class TestCookieSession:
    def test_signup_sets_a_cookie_scripts_cannot_read(self, client):
        r = signup(client)
        cookie = r.headers["set-cookie"]
        assert config.COOKIE_NAME in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie and "Secure" in cookie
        assert client.get("/auth/me").json()["email"] == "cookie@example.com"  # the cookie alone signs you in

    def test_terms_must_be_accepted(self, client):
        r = client.post("/auth/register", json={"email": "no@example.com", "password": "password123"})
        assert r.status_code == 422 and "Terms" in r.text

    def test_cookie_writes_need_our_header(self, client):
        signup(client)
        assert client.post("/trips", json={"destination": "Goa", "budget_total": 9000, "days_count": 2}).status_code == 403
        ok = client.post("/trips", headers={"X-Requested-With": "wander"},
                         json={"destination": "Goa", "budget_total": 9000, "days_count": 2})
        assert ok.status_code == 201

    def test_old_saved_token_swaps_for_the_cookie(self, client):
        h, _ = register(client)
        client.cookies.clear()
        r = client.post("/auth/session", headers=h)
        assert r.status_code == 200 and config.COOKIE_NAME in r.headers["set-cookie"]

    def test_logout_clears_the_cookie(self, client):
        signup(client)
        client.post("/auth/logout", headers={"X-Requested-With": "wander"})
        assert client.get("/auth/me").status_code == 401


class TestSignOutEverywhere:
    def test_every_older_login_stops_working(self, client):
        h, _ = register(client)
        other_device = dict(h)
        assert client.post("/auth/logout-all", headers=h).status_code == 204
        assert client.get("/auth/me", headers=other_device).status_code == 401

    def test_password_change_keeps_this_device_and_signs_out_the_rest(self, client):
        h, _ = register(client, email="pw@example.com")
        assert client.post("/auth/password", headers=h, json={"current_password": "nope12345", "new_password": "newpassword1"}).status_code == 401
        r = client.post("/auth/password", headers=h, json={"current_password": "password123", "new_password": "newpassword1"})
        assert r.status_code == 200
        assert client.get("/auth/me", headers=h).status_code == 401  # the old token is dead
        assert client.get("/auth/me", headers={"Authorization": "Bearer " + r.json()["access_token"]}).status_code == 200
        assert client.post("/auth/login", json={"email": "pw@example.com", "password": "newpassword1"}).status_code == 200


class TestReset:
    def test_forgot_answers_the_same_for_unknown_emails(self, client):
        register(client, email="known@example.com")
        a = client.post("/auth/forgot", json={"email": "known@example.com"})
        b = client.post("/auth/forgot", json={"email": "unknown@example.com"})
        assert a.status_code == b.status_code == 202 and a.json() == b.json()

    def test_reset_link_works_once_and_signs_out_old_logins(self, client):
        h, _ = register(client, email="reset@example.com")
        client.post("/auth/forgot", json={"email": "reset@example.com"})
        token = last_link("/reset")
        r = client.post("/auth/reset", json={"token": token, "password": "brandnew123"})
        assert r.status_code == 200
        assert client.post("/auth/reset", json={"token": token, "password": "again12345"}).status_code == 400
        assert client.get("/auth/me", headers=h).status_code == 401
        assert client.post("/auth/login", json={"email": "reset@example.com", "password": "brandnew123"}).status_code == 200

    def test_a_made_up_token_does_nothing(self, client):
        assert client.post("/auth/reset", json={"token": "x" * 43, "password": "brandnew123"}).status_code == 400


class TestVerification:
    def test_posting_and_messaging_need_a_confirmed_email(self, client, monkeypatch):
        monkeypatch.setattr(config, "REQUIRE_VERIFIED_FOR_SOCIAL", True)
        h, _ = register(client, email="newbie@example.com")
        client.post("/social/profile", headers=h, json={"username": "new.bie", "display_name": "New", "adult_confirmed": True})
        assert client.get("/auth/me", headers=h).json()["email_verified"] is False
        r = client.post("/dm/conversations/direct", headers=h, json={"username": "new.bie"})
        assert r.status_code == 403 and "Confirm your email" in r.json()["detail"]
        token = last_link("/verify")
        assert client.post("/auth/verify", json={"token": token}).status_code == 200
        assert client.get("/auth/me", headers=h).json()["email_verified"] is True

    def test_resend_is_limited(self, client):
        h, _ = register(client)
        for _ in range(3):
            assert client.post("/auth/verify/resend", headers=h).status_code == 202
        assert client.post("/auth/verify/resend", headers=h).status_code == 429


class TestSuspended:
    def test_a_suspended_account_is_locked_out(self, client, db):
        import datetime
        from app.models.user import User
        h, user = register(client, email="bad@example.com")
        u = db.get(User, __import__("uuid").UUID(user["id"]))
        u.banned_at, u.ban_reason = datetime.datetime.now(datetime.timezone.utc), "Harassment."
        db.flush()
        assert client.get("/auth/me", headers=h).status_code == 403
        r = client.post("/auth/login", json={"email": "bad@example.com", "password": "password123"})
        assert r.status_code == 403 and "suspended" in r.json()["detail"]


def test_chat_socket_refuses_other_websites(client):
    with pytest.raises(Exception):
        with client.websocket_connect("/dm/ws", headers={"origin": "https://evil.example"}) as ws:
            ws.receive_json()


def test_download_my_data(client, trip, auth):
    client.post("/social/profile", headers=auth.headers, json={"username": "data.owner", "display_name": "Data", "adult_confirmed": True})
    r = client.get("/auth/me/export", headers=auth.headers)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["account"]["email"] == auth.user["email"] and data["profile"]["username"] == "data.owner"
    assert data["trips"][0]["destination"] == "Goa" and data["trips"][0]["days"][0]["stops"]
    assert "password" not in r.text and "password_hash" not in r.text


def test_browser_errors_are_logged_without_personal_data(client, caplog):
    import logging
    with caplog.at_level(logging.WARNING):
        r = client.post("/client-errors", json={"message": "TypeError for jane@example.com", "path": "/reset?token=SECRET123"})
    assert r.status_code == 202
    text = caplog.text
    assert "TypeError" in text and "jane@example.com" not in text and "SECRET123" not in text
