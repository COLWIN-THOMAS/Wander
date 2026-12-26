import logging
from contextlib import asynccontextmanager

from typing import Optional

from pydantic import BaseModel, Field
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

import app.models  # noqa: F401  registers every table on Base.metadata before any route runs
from app import config
from app.security import client_ip
from app.database import engine, get_db
from app.routers import admin, auth, chat, dm, itinerary, media, notifications, places, public, social, tracker, trips, weather as weather_router
from app.services import google_places, llm, weather, limits, longtrip, monitoring

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("app")

if not config.JWT_SECRET or len(config.JWT_SECRET) < 32:
    raise RuntimeError("JWT_SECRET must be set to a random string of at least 32 characters (see .env.example)")

for _name, _value in (("ANTHROPIC_API_KEY", config.ANTHROPIC_API_KEY), ("GOOGLE_PLACES_API_KEY", config.GOOGLE_PLACES_API_KEY)):
    if not _value:
        log.warning("%s is not set - the features that depend on it will fail", _name)

monitoring.init()  # before the app is built, so its integrations see every request


@asynccontextmanager
async def _lifespan(_: FastAPI):
    longtrip.ensure_dispatcher()  # long-trip parts left queued or half-done by a restart carry on
    yield


app = FastAPI(title="Budget Travel Chatbot API", lifespan=_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,  # an explicit list: credentials are never allowed for "*"
    allow_credentials=True,  # the website's login is an httpOnly cookie
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Accept", "Authorization", "X-Requested-With"],
)


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if config.COOKIE_SECURE and request.url.scheme == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


# Operational detail goes to the log; clients get a generic message (no config or upstream internals).
@app.exception_handler(llm.LLMUnavailable)
async def _llm_unavailable(_: Request, exc: llm.LLMUnavailable):
    log.error("LLM unavailable: %s", exc)
    from app.services import usage
    detail = usage.PAUSED if str(exc) == usage.PAUSED else "The assistant is temporarily unavailable. Please try again in a moment."
    return JSONResponse(status_code=503, content={"detail": detail})


@app.exception_handler(google_places.PlacesError)
async def _places_error(_: Request, exc: google_places.PlacesError):
    log.error("Places error: %s", exc)
    return JSONResponse(status_code=502, content={"detail": "Place information is temporarily unavailable. Please try again."})


@app.exception_handler(weather.WeatherError)
async def _weather_error(_: Request, exc: weather.WeatherError):
    log.error("Weather error: %s", exc)
    return JSONResponse(status_code=502, content={"detail": "Weather is temporarily unavailable."})


for r in (auth, trips, itinerary, tracker, places, chat, public, social, media, dm, admin, notifications):
    app.include_router(r.router)
app.include_router(weather_router.router)



@app.get("/health")
def health_check():
    """For uptime checks (e.g. a free UptimeRobot monitor every 5 minutes)."""
    return {"status": "ok"}


class ClientError(BaseModel):
    message: str = Field(max_length=1000)
    stack: Optional[str] = Field(default=None, max_length=8000)
    path: Optional[str] = Field(default=None, max_length=500)


class ClientEvent(BaseModel):
    name: str = Field(max_length=40)
    props: Optional[dict] = None


@app.post("/events", status_code=202)
def client_event(payload: ClientEvent, request: Request, db=Depends(get_db)):
    """A few things only the browser knows (a booking link was opened). Allowed names only, rate-limited."""
    from app.deps import user_for_token
    from app.services import analytics
    if payload.name not in analytics.CLIENT_EVENTS:
        return {"ok": False}
    ip = client_ip(request)
    if limits.blocked("events:" + ip, 120, 3600):
        return {"ok": False}
    limits.add("events:" + ip, 3600)
    token = request.cookies.get(config.COOKIE_NAME) or (request.headers.get("authorization") or "")[7:] or None
    user = user_for_token(db, token)
    props = {k: v for k, v in (payload.props or {}).items() if isinstance(k, str)} if isinstance(payload.props, dict) else {}
    analytics.track(db, user.id if user else None, payload.name, **dict(list(props.items())[:6]))
    db.commit()
    return {"ok": True}


@app.post("/client-errors", status_code=202)
def client_errors(payload: ClientError, request: Request):
    """Errors that happened in someone's browser, so we hear about them. Rate-limited, no personal data kept."""
    ip = client_ip(request)
    if not limits.blocked("clienterr:" + ip, 30, 3600):
        limits.add("clienterr:" + ip, 3600)
        monitoring.client_error(payload.message, payload.stack, payload.path, request.headers.get("user-agent"))
    return {"ok": True}


@app.get("/health/db")
def db_check():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"database": "connected"}
    except Exception:
        return JSONResponse(status_code=503, content={"database": "unavailable"})
