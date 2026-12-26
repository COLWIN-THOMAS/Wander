import hashlib
import hmac
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

import bcrypt
import jwt

from app import config

# A valid bcrypt hash of a random string; used to equalise login timing when the email is unknown.
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt())


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: Optional[str]) -> bool:
    target = password_hash.encode("utf-8") if password_hash else _DUMMY_HASH
    try:
        ok = bcrypt.checkpw(password.encode("utf-8"), target)
    except ValueError:
        return False
    return ok and password_hash is not None


def create_access_token(user_id: uuid.UUID, token_version: int = 0) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=config.JWT_EXPIRE_MINUTES)
    claims = {"sub": str(user_id), "exp": expire, "tv": int(token_version or 0)}
    return jwt.encode(claims, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_claims(token: str) -> Optional[Tuple[uuid.UUID, int]]:
    """(user id, token version) of a valid, unexpired login token; None otherwise."""
    try:
        payload = jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM])
        return uuid.UUID(payload["sub"]), int(payload.get("tv", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None


def decode_access_token(token: str) -> Optional[uuid.UUID]:
    claims = decode_claims(token)
    return claims[0] if claims else None


# --- Signed photo URLs -------------------------------------------------------
# Place photos are billed per fetch, so the proxy only serves URLs that this server signed.

def _photo_signature(name: str, width: int, exp: int) -> str:
    msg = "{}|{}|{}".format(name, width, exp).encode("utf-8")
    return hmac.new(config.JWT_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def sign_photo(name: str, width: int = 800, ttl_seconds: int = 6 * 3600, stable: bool = False) -> dict:
    """stable=True gives the same link all day (valid until the end of tomorrow, UTC), so the
    browser's cache can reuse a trip photo instead of re-fetching - and re-paying for - it."""
    now = int(time.time())
    exp = (now // 86400 + 2) * 86400 if stable else now + ttl_seconds
    return {"name": name, "w": width, "exp": exp, "sig": _photo_signature(name, width, exp)}


def verify_photo(name: str, width: int, exp: int, sig: str) -> bool:
    if exp < int(time.time()):
        return False
    return hmac.compare_digest(_photo_signature(name, width, exp), sig)


# --- Login throttling ----------------------------------------------------------
class FailureThrottle:
    """Failed logins per (client, email): 8 in 15 minutes locks that pair out for a while. Counts live in
    the shared limiter (services/limits), so with Redis every server sees the same attempts."""

    def __init__(self, limit: int = 8, window_seconds: int = 900) -> None:
        self.limit, self.window = limit, window_seconds

    @staticmethod
    def _key(key) -> str:
        return "login:" + "|".join(str(k) for k in (key if isinstance(key, tuple) else (key,)))

    def blocked(self, key) -> bool:
        from app.services import limits
        return limits.blocked(self._key(key), self.limit, self.window)

    def record_failure(self, key) -> None:
        from app.services import limits
        limits.add(self._key(key), self.window)

    def reset(self, key) -> None:
        from app.services import limits
        limits.reset(self._key(key))

    def clear(self) -> None:
        from app.services import limits
        limits.clear()


login_throttle = FailureThrottle()


def client_ip(request) -> str:
    """The caller's address. X-Forwarded-For is only believed behind a proxy we run (TRUST_PROXY)."""
    if config.TRUST_PROXY:
        fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        if fwd:
            return fwd[:64]
    return (request.client.host if request.client else "unknown")[:64]
