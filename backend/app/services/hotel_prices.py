"""Typical nightly hotel rates. Google Places almost never publishes hotel prices, and an LLM asked to
plan a whole trip guesses them badly (a luxury palace at a budget rate). One small batched call per
destination prices the actual candidate hotels, and the planner and the stays list both use it."""
import json
import logging
import threading
import time
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel

from app import config
from app.services import llm

log = logging.getLogger(__name__)

_TTL_SECONDS = 6 * 3600
_cache: Dict[Tuple[str, str], Tuple[float, float]] = {}
_lock = threading.Lock()


class _Estimate(BaseModel):
    name: str
    nightly_inr: float


class _Estimates(BaseModel):
    stays: List[_Estimate]


SYSTEM = """You estimate hotel prices in India. For each hotel listed, give the typical nightly rate in Indian rupees
for one standard double room, for the season given, based on what you know about the property (luxury palaces and
5-star chains are expensive; hostels and guest houses are cheap), its rating and its area. Return every hotel exactly
once, with the name exactly as given. Never refuse: give your best realistic number."""


def _name(p: dict) -> str:
    return (p.get("displayName") or {}).get("text", "").strip()


def estimate(destination: str, places: List[dict], season: Optional[str] = None) -> Dict[str, float]:
    """{lowercased hotel name: typical nightly rate}. Cached per destination, so repeat lookups are free.
    Best effort: an unavailable LLM just means fewer prices, never an error."""
    dest = destination.strip().lower()
    now = time.time()
    out: Dict[str, float] = {}
    missing: List[dict] = []
    with _lock:
        for p in places:
            key = _name(p).lower()
            hit = _cache.get((dest, key))
            if hit and now - hit[0] < _TTL_SECONDS:
                out[key] = hit[1]
            elif key:
                missing.append(p)
    if not missing:
        return out
    listing = [{"name": _name(p), "rating": p.get("rating"), "address": p.get("formattedAddress")} for p in missing]
    try:
        client = llm.get_client()
        resp = llm.call_api(lambda: client.messages.parse(
            model=config.CHAT_MODEL,
            max_tokens=1500,
            system=SYSTEM,
            messages=[{"role": "user", "content": "<destination>{}</destination>\n<season>{}</season>\n<hotels>{}</hotels>".format(
                llm.wrap_user_text(destination), season or "typical season", json.dumps(listing, ensure_ascii=False))}],
            output_format=_Estimates,
        ))
    except llm.LLMUnavailable as e:
        log.warning("hotel price estimates unavailable: %s", e)
        return out
    parsed = resp.parsed_output
    with _lock:
        if len(_cache) > 3000:
            _cache.clear()
        for e in (parsed.stays if parsed else []):
            if e.nightly_inr > 0:
                key = e.name.strip().lower()
                out[key] = e.nightly_inr
                _cache[(dest, key)] = (now, e.nightly_inr)
    return out
