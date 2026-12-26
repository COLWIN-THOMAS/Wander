"""Live progress while a plan is being built, so the traveller watches it come together
(places found, then each day as it's written) instead of staring at a spinner for a minute.

Kept for 15 minutes - in Redis when REDIS_URL is set (so the page can ask any server), otherwise in this
process's memory. The page that shows it falls back to a plain animation if it finds nothing. The planner reports into
whatever key `tracking()` set for the current request; with no key set, reporting does nothing.
"""
import json
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Dict, List, Optional

_TTL_SECONDS = 15 * 60
_current: ContextVar[Optional[str]] = ContextVar("plan_progress_key", default=None)
_store: Dict[str, dict] = {}
_lock = threading.Lock()


def _redis():
    from app.services import shared_state
    return shared_state.redis()


def _load(key: str) -> Optional[dict]:
    r = _redis()
    if r is not None:
        raw = r.get("progress:" + key)
        return json.loads(raw) if raw else None
    return _store.get(key)


def _save(key: str, entry: dict) -> None:
    r = _redis()
    if r is not None:
        r.set("progress:" + key, json.dumps(entry), ex=_TTL_SECONDS)
        return
    _store[key] = entry


def _blank() -> dict:
    return {"stage": "starting", "message": "Getting started…", "highlights": [], "days": [], "done": False, "updated": time.time()}


@contextmanager
def tracking(key: str):
    """Everything the planner reports inside this block is recorded under `key`."""
    with _lock:
        now = time.time()
        for k in [k for k, v in _store.items() if now - v["updated"] > _TTL_SECONDS]:
            del _store[k]
        _save(key, _blank())
    token = _current.set(key)
    try:
        yield
    finally:
        _current.reset(token)
        with _lock:
            entry = _load(key)
            if entry is not None:
                entry.update(done=True, updated=time.time())
                _save(key, entry)


def _update(**fields) -> None:
    key = _current.get()
    if key is None:
        return
    with _lock:
        entry = _load(key)
        if entry is not None:
            entry.update(fields, updated=time.time())
            _save(key, entry)


def stage(name: str, message: str) -> None:
    _update(stage=name, message=message)


def highlights(names: List[str]) -> None:
    """A few real, famous places we found - shown while the days are still being written."""
    key = _current.get()
    if key is None:
        return
    with _lock:
        entry = _load(key)
        if entry is not None:
            seen = entry["highlights"]
            entry["highlights"] = (seen + [n for n in names if n and n not in seen])[:8]
            _save(key, entry)


def day(day_number: int, city: Optional[str], places: List[str]) -> None:
    key = _current.get()
    if key is None:
        return
    with _lock:
        entry = _load(key)
        if entry is not None:
            days = [d for d in entry["days"] if d["day_number"] != day_number]
            days.append({"day_number": day_number, "city": city, "places": places[:6]})
            entry.update(days=sorted(days, key=lambda d: d["day_number"]), updated=time.time())
            _save(key, entry)


def restart_days(message: str) -> None:
    """The first draft broke a rule (e.g. over budget) and is being redone."""
    _update(stage="refining", message=message, days=[])


def get(key: str) -> Optional[dict]:
    with _lock:
        entry = _load(key)
        return None if entry is None else {k: v for k, v in entry.items() if k != "updated"}
