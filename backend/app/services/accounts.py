"""Account links sent by email: verify an address, reset a password. Tokens are random, stored only as
SHA-256 hashes, single use, and short-lived."""
import datetime
import hashlib
import secrets
import uuid
from typing import Optional
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app import config
from app.models.auth_token import AuthToken
from app.models.user import User
from app.services import email

TTL = {"verify": datetime.timedelta(days=3), "reset": datetime.timedelta(minutes=30)}


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _issue(db: Session, user: User, purpose: str) -> str:
    # one live link per purpose: asking again replaces the old one
    db.query(AuthToken).filter(AuthToken.user_id == user.id, AuthToken.purpose == purpose, AuthToken.used_at.is_(None)).delete()
    token = secrets.token_urlsafe(32)
    db.add(AuthToken(id=uuid.uuid4(), user_id=user.id, purpose=purpose, token_hash=_hash(token), expires_at=_now() + TTL[purpose]))
    db.flush()
    return token


def _link(path: str, token: str) -> str:
    return "{}{}?{}".format(config.APP_URL.rstrip("/"), path, urlencode({"token": token}))


def send_verification(db: Session, user: User) -> None:
    email.verify_email(user.email, _link("/verify", _issue(db, user, "verify")))


def send_reset(db: Session, user: User) -> None:
    email.reset_password(user.email, _link("/reset", _issue(db, user, "reset")))


def redeem(db: Session, token: str, purpose: str) -> Optional[User]:
    """The account a valid, unused, unexpired token belongs to (and marks it used); None otherwise."""
    if not token or len(token) > 200:
        return None
    row = db.query(AuthToken).filter(AuthToken.token_hash == _hash(token), AuthToken.purpose == purpose).with_for_update().first()
    if row is None or row.used_at is not None or row.expires_at < _now():
        return None
    row.used_at = _now()
    return db.get(User, row.user_id)


def mark_verified(user: User) -> None:
    if user.email_verified_at is None:
        user.email_verified_at = _now()
