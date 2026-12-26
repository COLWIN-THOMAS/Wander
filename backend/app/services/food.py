"""'Where's good food near me?' - real nearby places for the right meal, matched to the diet. No LLM."""
from typing import List, Optional
from urllib.parse import urlencode

from app.security import sign_photo
from app.services import dates, google_places

MEALS = ("breakfast", "lunch", "snacks", "dinner")
_TERMS = {
    "breakfast": "breakfast cafe",
    "lunch": "lunch restaurant",
    "snacks": "street food snacks",
    "dinner": "dinner restaurant",
}


def meal_now() -> str:
    h = dates.now_ist().hour
    if h < 11:
        return "breakfast"
    if h < 16:
        return "lunch"
    if h < 19:
        return "snacks"
    return "dinner"


def query_for(meal: str, diet: Optional[str]) -> str:
    term = _TERMS.get(meal, "restaurant")
    return ("pure veg " + term) if diet == "veg" else term


def _photo(place: dict) -> Optional[str]:
    for p in place.get("photos") or []:
        ref = p.get("name", "")
        if google_places.PHOTO_NAME_RE.match(ref):
            return "/places/photo?" + urlencode(sign_photo(ref, 800))
    return None


def nearby(meal: Optional[str], diet: Optional[str], lat: Optional[float], lon: Optional[float],
           destination: Optional[str] = None, limit: int = 6) -> dict:
    meal = meal if meal in MEALS else meal_now()
    query = query_for(meal, diet)
    if lat is not None and lon is not None:
        raw = google_places.search_near(query, lat, lon)
    elif destination:
        raw = google_places.search_places(destination, "restaurant", query_term=query)
    else:
        raw = []
    ranked = sorted(
        (p for p in raw if (p.get("rating") or 0) >= 3.8),
        key=lambda p: (p.get("rating") or 0) * (1 + min(p.get("userRatingCount") or 0, 2000) / 2000),
        reverse=True,
    )[:limit]
    places: List[dict] = []
    for p in ranked:
        loc = p.get("location") or {}
        places.append({
            "id": p.get("id"),
            "name": (p.get("displayName") or {}).get("text", "Unknown"),
            "rating": p.get("rating"),
            "rating_count": p.get("userRatingCount"),
            "address": p.get("formattedAddress"),
            "price_level": (p.get("priceLevel") or "").replace("PRICE_LEVEL_", "").replace("_", " ").title() or None,
            "lat": loc.get("latitude"),
            "lon": loc.get("longitude"),
            "photo": _photo(p),
        })
    return {"meal": meal, "diet": diet or "any", "places": places}
