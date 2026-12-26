"""Errors you'd otherwise never hear about. With SENTRY_DSN set (Sentry's free tier), server errors and
errors reported from people's browsers go to Sentry; without it they're only logged.

Privacy: no personal data is sent - no cookies, auth headers, request bodies or emails - only the error,
where it happened, and the app version."""
import logging
import re
from typing import Optional

from app import config

log = logging.getLogger(__name__)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_enabled = False


def _scrub(event, hint):
    req = event.get("request") or {}
    for k in ("cookies", "data"):
        req.pop(k, None)
    headers = req.get("headers") or {}
    for h in list(headers):
        if h.lower() in ("authorization", "cookie", "x-forwarded-for"):
            headers.pop(h, None)
    if "query_string" in req:
        req["query_string"] = ""  # reset/verify links carry one-time tokens
    event.pop("user", None)
    return event


def init() -> None:
    global _enabled
    if not config.SENTRY_DSN or _enabled:
        return
    import sentry_sdk
    sentry_sdk.init(dsn=config.SENTRY_DSN, environment=config.APP_ENV, send_default_pii=False,
                    traces_sample_rate=config.SENTRY_TRACES_RATE, before_send=_scrub)
    _enabled = True
    log.info("error monitoring on (Sentry)")


def clean(text: Optional[str], limit: int = 2000) -> str:
    """Strip emails and URL query strings out of client-sent error text."""
    text = _EMAIL.sub("[email]", text or "")
    text = re.sub(r"\?[^\s\"')]*", "", text)
    return text[:limit]


def client_error(message: str, stack: Optional[str], path: Optional[str], agent: Optional[str]) -> None:
    msg, where = clean(message, 300), clean(path, 200)
    log.warning("browser error on %s: %s", where, msg)
    if _enabled:
        import sentry_sdk
        with sentry_sdk.new_scope() as scope:
            scope.set_tag("source", "browser")
            scope.set_context("browser", {"path": where, "stack": clean(stack), "agent": (agent or "")[:200]})
            sentry_sdk.capture_message("Browser: " + msg, level="error")
