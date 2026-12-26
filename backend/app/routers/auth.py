"""Accounts: sign up (with terms consent), sign in, a secure session cookie, sign out (everywhere),
password change and reset, and email verification.

The website keeps the login in an httpOnly cookie that page scripts can't read; apps and tests may
send the same token as a Bearer header. Every login carries the account's token_version, so a password
change or "sign out everywhere" ends all older logins at once."""
import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.deps import _bearer, get_current_user, user_for_token
from app.models.user import User
from app.schemas.auth import Credentials, PasswordField, RegisterRequest, TokenResponse, UserOut
from app.security import client_ip, create_access_token, hash_password, login_throttle, verify_password
from fastapi.responses import JSONResponse

from app.services import accounts, analytics, limits, privacy

router = APIRouter(prefix="/auth", tags=["auth"])


class DeleteAccountRequest(BaseModel):
    password: str  # re-confirmation: a leaked/stale token alone must not be enough to delete the account


class ForgotRequest(BaseModel):
    email: EmailStr


class ResetRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: PasswordField


class VerifyRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=72)
    new_password: PasswordField


def _signed_in(response: Response, user: User) -> dict:
    """Issue a login: as the httpOnly cookie for the website, and in the body for apps."""
    token = create_access_token(user.id, user.token_version or 0)
    response.set_cookie(
        config.COOKIE_NAME, token, max_age=config.JWT_EXPIRE_MINUTES * 60, httponly=True,
        secure=config.COOKIE_SECURE, samesite="lax", path="/", domain=config.COOKIE_DOMAIN,
    )
    return {"access_token": token, "user": user}


def _signed_out(response: Response) -> None:
    response.delete_cookie(config.COOKIE_NAME, path="/", domain=config.COOKIE_DOMAIN,
                           secure=config.COOKIE_SECURE, httponly=True, samesite="lax")


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if (limits.blocked("signup-h:" + ip, config.SIGNUPS_PER_HOUR_PER_IP, 3600)
            or limits.blocked("signup-d:" + ip, config.SIGNUPS_PER_DAY_PER_IP, 86400)):
        raise HTTPException(status_code=429, detail="Too many new accounts from this network. Please try again later.")
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(email=email, name=payload.name, password_hash=hash_password(payload.password),
                terms_accepted_at=datetime.datetime.now(datetime.timezone.utc))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered")
    accounts.send_verification(db, user)
    analytics.track(db, user.id, "signed_up")
    db.commit()
    db.refresh(user)
    limits.add("signup-h:" + ip, 3600)
    limits.add("signup-d:" + ip, 86400)
    return _signed_in(response, user)


@router.post("/login", response_model=TokenResponse)
def login(payload: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.lower()
    key = (client_ip(request), email)
    if login_throttle.blocked(key):
        raise HTTPException(status_code=429, detail="Too many failed attempts. Please wait a few minutes and try again.")
    user = db.query(User).filter(User.email == email).first()
    if not verify_password(payload.password, user.password_hash if user else None):
        login_throttle.record_failure(key)
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    login_throttle.reset(key)
    if user.banned_at is not None:
        raise HTTPException(status_code=403, detail="This account is suspended." + (" " + user.ban_reason if user.ban_reason else ""))
    return _signed_in(response, user)


@router.post("/session", response_model=TokenResponse)
def session_from_token(response: Response, creds: HTTPAuthorizationCredentials = Depends(_bearer), db: Session = Depends(get_db)):
    """Swap a login kept by an older version of the website (a Bearer token) for the secure cookie."""
    user = user_for_token(db, creds.credentials if creds else None)
    if user is None or user.banned_at is not None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return _signed_in(response, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    _signed_out(response)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_everywhere(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Ends every login on every device (including this one)."""
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    _signed_out(response)


@router.post("/password", response_model=TokenResponse)
def change_password(payload: PasswordChange, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Your current password isn't right.")
    user.password_hash = hash_password(payload.new_password)
    user.token_version = (user.token_version or 0) + 1  # other devices are signed out; this one stays in
    db.commit()
    db.refresh(user)
    return _signed_in(response, user)


@router.post("/forgot", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(payload: ForgotRequest, request: Request, db: Session = Depends(get_db)):
    """Always the same answer, so nobody can use this to find out who has an account."""
    email = payload.email.lower()
    ip = client_ip(request)
    if limits.blocked("forgot-ip:" + ip, 10, 3600) or limits.blocked("forgot:" + email, 3, 3600):
        raise HTTPException(status_code=429, detail="Too many requests. Please try again in a while.")
    limits.add("forgot-ip:" + ip, 3600)
    limits.add("forgot:" + email, 3600)
    user = db.query(User).filter(User.email == email).first()
    if user is not None and user.banned_at is None:
        accounts.send_reset(db, user)
        db.commit()
    return {"ok": True}


@router.post("/reset", response_model=TokenResponse)
def reset_password(payload: ResetRequest, response: Response, db: Session = Depends(get_db)):
    user = accounts.redeem(db, payload.token, "reset")
    if user is None:
        raise HTTPException(status_code=400, detail="This reset link has expired or was already used. Ask for a new one.")
    user.password_hash = hash_password(payload.password)
    user.token_version = (user.token_version or 0) + 1  # anyone who had the old password is signed out
    accounts.mark_verified(user)  # they just proved they read this inbox
    login_throttle.clear()
    db.commit()
    db.refresh(user)
    return _signed_in(response, user)


@router.post("/verify")
def verify_email(payload: VerifyRequest, db: Session = Depends(get_db)):
    user = accounts.redeem(db, payload.token, "verify")
    if user is None:
        raise HTTPException(status_code=400, detail="This link has expired or was already used. Send yourself a new one.")
    accounts.mark_verified(user)
    db.commit()
    return {"ok": True}


@router.post("/verify/resend", status_code=status.HTTP_202_ACCEPTED)
def resend_verification(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.email_verified_at is not None:
        return {"ok": True, "already": True}
    if limits.blocked("verify:" + str(user.id), 3, 3600):
        raise HTTPException(status_code=429, detail="We've sent a few already - check your spam folder, or try again in an hour.")
    limits.add("verify:" + str(user.id), 3600)
    accounts.send_verification(db, user)
    db.commit()
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.get("/me/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything Wander holds about this account, as one downloadable JSON file."""
    if limits.blocked("export:" + str(user.id), 5, 86400):
        raise HTTPException(status_code=429, detail="You've downloaded your data a few times today. Try again tomorrow.")
    limits.add("export:" + str(user.id), 86400)
    name = "wander-data-{}.json".format(datetime.date.today().isoformat())
    return JSONResponse(privacy.export(db, user), headers={"Content-Disposition": 'attachment; filename="{}"'.format(name)})


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(payload: DeleteAccountRequest, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Permanently deletes the account and everything linked to it: trips, itinerary items,
    expenses, chat sessions and messages (all cascade via the database's foreign keys). This
    cannot be undone. See docs/privacy.md."""
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect password")
    db.delete(user)
    db.commit()
    _signed_out(response)
