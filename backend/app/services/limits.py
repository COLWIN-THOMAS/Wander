"""Sliding-window rate limits shared by the whole app (sign-ups, login failures, ...).

Kept in memory for one server; with REDIS_URL set they live in Redis, so every server sees the same
counts (see services/shared_state.py)."""
import threading
import time
from typing import Dict, List

_hits: Dict[str, List[float]] = {}
_lock = threading.Lock()


def _backend():
    from app.services import shared_state
    return shared_state.redis()


def count(key: str, window: int) -> int:
    r = _backend()
    if r is not None:
        now = time.time()
        r.zremrangebyscore("rl:" + key, 0, now - window)
        return int(r.zcard("rl:" + key))
    now = time.time()
    with _lock:
        recent = [t for t in _hits.get(key, []) if now - t < window]
        if recent:
            _hits[key] = recent
        else:
            _hits.pop(key, None)
        return len(recent)


def add(key: str, window: int) -> None:
    r = _backend()
    now = time.time()
    if r is not None:
        pipe = r.pipeline()
        pipe.zadd("rl:" + key, {"{:.6f}".format(now): now})
        pipe.expire("rl:" + key, window)
        pipe.execute()
        return
    with _lock:
        _hits.setdefault(key, []).append(now)
        if len(_hits) > 20000:  # bound memory under attack
            _hits.clear()


def blocked(key: str, limit: int, window: int) -> bool:
    return limit > 0 and count(key, window) >= limit


def reset(key: str) -> None:
    r = _backend()
    if r is not None:
        r.delete("rl:" + key)
        return
    with _lock:
        _hits.pop(key, None)


def clear() -> None:
    with _lock:
        _hits.clear()
