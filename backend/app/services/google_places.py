import json
import logging
import hashlib
import re
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx

from app import config

log = logging.getLogger(__name__)

BASE_URL = "https://places.googleapis.com/v1"

CATEGORY_QUERY_TERMS = {
    "hotel": "hotels",
    "restaurant": "restaurants",
    "attraction": "tourist attractions",
}

# Pro-tier fields only (cheaper, larger free quota). Photos/reviews live on the detail call.
# `location` (lat/lng) is Essentials-tier - no extra cost - and is what the deep-link builders need.
# photos/priceRange/userRatingCount sit in the same billing tier as rating/priceLevel, so they add
# no per-request cost; the photo *bytes* are only fetched (and billed) when a client displays one.
# regularOpeningHours is in that same (Enterprise) tier as rating/priceLevel, so it adds no cost either -
# the planner uses it to never send anyone to a closed place.
SEARCH_FIELD_MASK = (
    "places.id,places.displayName,places.rating,places.userRatingCount,places.priceLevel,places.priceRange,"
    "places.formattedAddress,places.location,places.photos,places.regularOpeningHours"
)
DETAIL_FIELD_MASK = (
    "id,displayName,formattedAddress,location,rating,priceLevel,currentOpeningHours,"
    "websiteUri,nationalPhoneNumber,photos,reviews,editorialSummary"
)

PLACE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,300}$")
PHOTO_NAME_RE = re.compile(r"^places/[A-Za-z0-9_-]+/photos/[A-Za-z0-9_-]+$")
_ALLOWED_PHOTO_HOSTS = ("googleusercontent.com", "ggpht.com")
_MAX_PHOTO_BYTES = 5 * 1024 * 1024

# Short-lived cache only: absorbs repeated taps without retaining place content.
_CACHE_TTL_SECONDS = 600
_cache: Dict[Tuple, Tuple[float, object]] = {}
_cache_lock = threading.Lock()


class PlacesError(Exception):
    """Google Places is unreachable, misconfigured, or rejected the request."""


def _cached(key: Tuple, loader: Callable[[], object]):
    """Google bills every search, so results are reused: per process, and across servers via Redis."""
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < _CACHE_TTL_SECONDS:
            return hit[1]
    from app.services import shared_state
    r = shared_state.redis()
    rkey = "gp:" + hashlib.sha256(json.dumps(key, default=str).encode()).hexdigest()
    if r is not None:
        try:
            raw = r.get(rkey)
            if raw:
                value = json.loads(raw)
                with _cache_lock:
                    _cache[key] = (now, value)
                return value
        except Exception as e:  # a cache problem must never break a search
            log.warning("shared cache read failed: %s", e.__class__.__name__)
    value = loader()
    if r is not None:
        try:
            r.set(rkey, json.dumps(value), ex=_CACHE_TTL_SECONDS)
        except Exception as e:
            log.warning("shared cache write failed: %s", e.__class__.__name__)
    with _cache_lock:
        if len(_cache) > 500:
            _cache.clear()
        _cache[key] = (now, value)
    return value


def recent_search_results() -> List[dict]:
    """Every place from searches still in the short-lived cache - e.g. the candidates the planner
    just looked at - so a freshly planned stop can be matched to its place without a new search."""
    now = time.time()
    with _cache_lock:
        lists = [v for k, (t, v) in _cache.items() if k[0] in ("search", "near") and now - t < _CACHE_TTL_SECONDS]
    return [p for places in lists if isinstance(places, list) for p in places]


def _headers(field_mask: str = "") -> dict:
    if not config.GOOGLE_PLACES_API_KEY:
        raise PlacesError("GOOGLE_PLACES_API_KEY is not set")
    headers = {"X-Goog-Api-Key": config.GOOGLE_PLACES_API_KEY}
    if field_mask:
        headers["X-Goog-FieldMask"] = field_mask
    return headers


def search_places(destination: str, category: str, query_term: Optional[str] = None) -> List[dict]:
    """`query_term` overrides the generic per-category search term (e.g. "adventure" instead of
    "tourist attractions") - used to pull in candidates matching a specific stated interest,
    which the generic term alone would never surface."""
    term = query_term or CATEGORY_QUERY_TERMS.get(category, category)
    query = "{} in {}".format(term, destination)

    def load():
        try:
            resp = httpx.post(
                BASE_URL + "/places:searchText",
                headers={**_headers(SEARCH_FIELD_MASK), "Content-Type": "application/json"},
                json={"textQuery": query},
                timeout=10.0,
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            raise PlacesError("Places search failed: {}".format(e.__class__.__name__)) from e
        return resp.json().get("places", [])

    return _cached(("search", destination.strip().lower(), category, term), load)


def get_place_details(place_id: str) -> dict:
    if not PLACE_ID_RE.match(place_id):
        raise PlacesError("Invalid place id")

    def load():
        try:
            resp = httpx.get(
                "{}/places/{}".format(BASE_URL, place_id),
                headers=_headers(DETAIL_FIELD_MASK),
                timeout=10.0,
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            raise PlacesError("Place details failed: {}".format(e.__class__.__name__)) from e
        return resp.json()

    return _cached(("detail", place_id), load)


def fetch_photo(name: str, width: int) -> Tuple[bytes, str]:
    """Resolve a photo reference to image bytes without ever exposing the API key to the client."""
    if not PHOTO_NAME_RE.match(name):
        raise PlacesError("Invalid photo reference")
    try:
        meta = httpx.get(
            "{}/{}/media".format(BASE_URL, name),
            headers=_headers(),
            params={"maxWidthPx": width, "skipHttpRedirect": "true"},
            timeout=10.0,
        )
        meta.raise_for_status()
        uri = meta.json().get("photoUri", "")
        host = urlparse(uri).hostname or ""
        if not any(host == h or host.endswith("." + h) for h in _ALLOWED_PHOTO_HOSTS):
            raise PlacesError("Unexpected photo host")
        img = httpx.get(uri, timeout=15.0)
        img.raise_for_status()
    except httpx.HTTPError as e:
        raise PlacesError("Photo fetch failed: {}".format(e.__class__.__name__)) from e
    if len(img.content) > _MAX_PHOTO_BYTES:
        raise PlacesError("Photo too large")
    return img.content, img.headers.get("content-type", "image/jpeg")


def search_near(query: str, lat: float, lon: float, radius_m: float = 2500.0) -> List[dict]:
    """Text search biased to a circle around the traveller (e.g. "breakfast cafes" near them)."""
    def load():
        try:
            resp = httpx.post(
                BASE_URL + "/places:searchText",
                headers={**_headers(SEARCH_FIELD_MASK), "Content-Type": "application/json"},
                json={
                    "textQuery": query,
                    "locationBias": {"circle": {"center": {"latitude": lat, "longitude": lon}, "radius": radius_m}},
                    "maxResultCount": 10,
                },
                timeout=10.0,
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            raise PlacesError("Places search failed: {}".format(e.__class__.__name__)) from e
        return resp.json().get("places", [])

    # ~110 m grid so nearby taps share a cache entry without pinning anyone's exact location.
    return _cached(("near", query, round(lat, 3), round(lon, 3)), load)
