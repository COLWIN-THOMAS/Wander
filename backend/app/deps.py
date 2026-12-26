import uuid

from typing import Optional, Tuple

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.trip import Trip
from app.models.user import User
from app import config
from app.security import decode_claims

_bearer = HTTPBearer(auto_error=False)
_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_HEADER = "x-requested-with"


def _token_from(request: Request, creds: Optional[HTTPAuthorizationCredentials]) -> Tuple[Optional[str], bool]:
    """(token, came from the cookie). Apps and tests send a Bearer header; the website uses the cookie."""
    if creds is not None:
        return creds.credentials, False
    token = request.cookies.get(config.COOKIE_NAME)
    return token, token is not None


def user_for_token(db: Session, token: Optional[str]) -> Optional[User]:
    """The account a login token belongs to - if it's valid, not signed out everywhere, and not suspended."""
    claims = decode_claims(token) if token else None
    if claims is None:
        return None
    user = db.get(User, claims[0])
    if user is None or claims[1] != (user.token_version or 0):
        return None
    return user


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    token, from_cookie = _token_from(request, creds)
    if from_cookie and request.method in _UNSAFE and not request.headers.get(CSRF_HEADER):
        # a cookie is sent by the browser automatically - even for a form on another site. Our own pages
        # add this header, which another site can't without our CORS approval.
        raise HTTPException(status_code=403, detail="Missing request header.")
    user = user_for_token(db, token)
    if user is None:
        raise unauthorized
    if user.banned_at is not None:
        raise HTTPException(status_code=403, detail="This account is suspended." + (" " + user.ban_reason if user.ban_reason else ""))
    return user


def get_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=404, detail="Not found")
    return user


def get_owned_trip(trip_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Trip:
    """404 (not 403) for other people's trips so ids can't be probed."""
    trip = db.query(Trip).filter(Trip.id == trip_id, Trip.user_id == user.id).first()
    if trip is None:
        raise HTTPException(status_code=404, detail="Trip not found")
    return trip
