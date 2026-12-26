"""'Getting there': flights vs trains vs buses vs a cab between the traveller's home city and the trip.

No booking site publishes an open price feed, so this does NOT fetch live fares. It gives honest,
clearly-labelled typical ranges from distance-based fare models (Indian Railways class rates,
typical AC-sleeper bus and domestic economy fares, outstation cab per-km rates) plus one-tap links
that open each comparison site's own search, prefilled wherever the site has a stable public URL.
"""
import datetime
import math
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote, urlencode

from app.services import weather

# Destination keyword -> (IATA code, airport city). Places without an airport map to the nearest one people use.
AIRPORTS: Dict[str, Tuple[str, str]] = {
    "delhi": ("DEL", "Delhi"), "new delhi": ("DEL", "Delhi"), "noida": ("DEL", "Delhi"), "gurugram": ("DEL", "Delhi"),
    "gurgaon": ("DEL", "Delhi"), "agra": ("AGR", "Agra"), "mumbai": ("BOM", "Mumbai"), "bombay": ("BOM", "Mumbai"),
    "bengaluru": ("BLR", "Bengaluru"), "bangalore": ("BLR", "Bengaluru"), "chennai": ("MAA", "Chennai"),
    "kolkata": ("CCU", "Kolkata"), "hyderabad": ("HYD", "Hyderabad"), "goa": ("GOI", "Goa"), "gokarna": ("GOI", "Goa"),
    "kochi": ("COK", "Kochi"), "cochin": ("COK", "Kochi"), "alleppey": ("COK", "Kochi"), "alappuzha": ("COK", "Kochi"),
    "munnar": ("COK", "Kochi"), "kumarakom": ("COK", "Kochi"), "thiruvananthapuram": ("TRV", "Thiruvananthapuram"),
    "trivandrum": ("TRV", "Thiruvananthapuram"), "varkala": ("TRV", "Thiruvananthapuram"), "kovalam": ("TRV", "Thiruvananthapuram"),
    "jaipur": ("JAI", "Jaipur"), "pushkar": ("JAI", "Jaipur"), "ajmer": ("JAI", "Jaipur"), "udaipur": ("UDR", "Udaipur"),
    "jodhpur": ("JDH", "Jodhpur"), "jaisalmer": ("JSA", "Jaisalmer"), "ahmedabad": ("AMD", "Ahmedabad"),
    "pune": ("PNQ", "Pune"), "lonavala": ("PNQ", "Pune"), "lucknow": ("LKO", "Lucknow"), "varanasi": ("VNS", "Varanasi"),
    "banaras": ("VNS", "Varanasi"), "leh": ("IXL", "Leh"), "ladakh": ("IXL", "Leh"), "srinagar": ("SXR", "Srinagar"),
    "gulmarg": ("SXR", "Srinagar"), "pahalgam": ("SXR", "Srinagar"), "jammu": ("IXJ", "Jammu"),
    "darjeeling": ("IXB", "Bagdogra"), "gangtok": ("IXB", "Bagdogra"), "sikkim": ("IXB", "Bagdogra"),
    "siliguri": ("IXB", "Bagdogra"), "rishikesh": ("DED", "Dehradun"), "haridwar": ("DED", "Dehradun"),
    "dehradun": ("DED", "Dehradun"), "mussoorie": ("DED", "Dehradun"), "manali": ("KUU", "Kullu"), "kullu": ("KUU", "Kullu"),
    "dharamshala": ("DHM", "Dharamshala"), "mcleodganj": ("DHM", "Dharamshala"), "shimla": ("IXC", "Chandigarh"),
    "chandigarh": ("IXC", "Chandigarh"), "amritsar": ("ATQ", "Amritsar"), "port blair": ("IXZ", "Port Blair"),
    "andaman": ("IXZ", "Port Blair"), "havelock": ("IXZ", "Port Blair"), "guwahati": ("GAU", "Guwahati"),
    "shillong": ("GAU", "Guwahati"), "meghalaya": ("GAU", "Guwahati"), "patna": ("PAT", "Patna"),
    "bhubaneswar": ("BBI", "Bhubaneswar"), "puri": ("BBI", "Bhubaneswar"), "mangaluru": ("IXE", "Mangaluru"),
    "mangalore": ("IXE", "Mangaluru"), "coorg": ("IXE", "Mangaluru"), "kozhikode": ("CCJ", "Kozhikode"),
    "calicut": ("CCJ", "Kozhikode"), "wayanad": ("CCJ", "Kozhikode"), "madurai": ("IXM", "Madurai"),
    "coimbatore": ("CJB", "Coimbatore"), "ooty": ("CJB", "Coimbatore"), "visakhapatnam": ("VTZ", "Visakhapatnam"),
    "vizag": ("VTZ", "Visakhapatnam"), "nagpur": ("NAG", "Nagpur"), "indore": ("IDR", "Indore"), "ujjain": ("IDR", "Indore"),
    "bhopal": ("BHO", "Bhopal"), "ranchi": ("IXR", "Ranchi"), "raipur": ("RPR", "Raipur"), "surat": ("STV", "Surat"),
    "vadodara": ("BDQ", "Vadodara"), "rajkot": ("RAJ", "Rajkot"), "aurangabad": ("IXU", "Aurangabad"),
    "tirupati": ("TIR", "Tirupati"), "pondicherry": ("MAA", "Chennai"), "puducherry": ("MAA", "Chennai"),
    "mysuru": ("BLR", "Bengaluru"), "mysore": ("BLR", "Bengaluru"), "hampi": ("HBX", "Hubballi"), "hubli": ("HBX", "Hubballi"),
    "imphal": ("IMF", "Imphal"), "agartala": ("IXA", "Agartala"), "dibrugarh": ("DIB", "Dibrugarh"),
    "gwalior": ("GWL", "Gwalior"), "jabalpur": ("JLR", "Jabalpur"), "khajuraho": ("HJR", "Khajuraho"),
}

DISCLAIMER = (
    "Fares are typical ranges for one adult, worked out from distance — not live prices. "
    "Tap a site to see today's real fares and book."
)


class GettingThereError(Exception):
    pass


def airport_for(place: str) -> Optional[Tuple[str, str]]:
    p = place.lower()
    # longest keyword first so "new delhi" wins over "delhi", "port blair" over nothing, etc.
    for key in sorted(AIRPORTS, key=len, reverse=True):
        if re.search(r"\b{}\b".format(re.escape(key)), p):
            return AIRPORTS[key]
    return None


def _km(a: dict, b: dict) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a["latitude"], a["longitude"], b["latitude"], b["longitude"]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _r(x: float, step: int = 50) -> int:
    return int(round(x / step) * step)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _link(name: str, url: str, prefilled: bool) -> dict:
    return {"name": name, "url": url, "prefilled": prefilled}


def _hours(h: float) -> str:
    hh, mm = int(h), int(round((h - int(h)) * 60 / 5) * 5)
    if mm == 60:
        hh, mm = hh + 1, 0
    return "{}h {:02d}m".format(hh, mm) if hh else "{}m".format(mm)


def compare(origin: str, destination: str, travel_date: Optional[datetime.date]) -> dict:
    try:
        o = weather.geocode(origin)
        d = weather.geocode(destination)
    except weather.WeatherError as e:
        raise GettingThereError("Couldn't find one of those places on the map ({}).".format(e))
    km = _km(o, d)
    if km < 15:
        raise GettingThereError("{} and {} are the same place — no long-distance travel needed.".format(origin, destination))
    road_km, rail_km = km * 1.3, km * 1.25
    when = travel_date or (datetime.date.today() + datetime.timedelta(days=30))
    o_name, d_name = o["name"], d["name"]
    google = lambda q: "https://www.google.com/search?" + urlencode({"q": q})  # noqa: E731

    modes: List[dict] = []

    oa, da = airport_for(origin) or airport_for(o_name), airport_for(destination) or airport_for(d_name)
    if km >= 300:
        if oa and da and oa[0] != da[0]:
            hours = 2.5 + 0.75 + km / 750  # airport time + taxi/landing + cruise
            lo, hi = _r(2200 + 2.6 * km, 100), _r(4200 + 5.8 * km, 100)
            ddmmyyyy, yymmdd = when.strftime("%d/%m/%Y"), when.strftime("%y%m%d")
            modes.append({
                "mode": "flight", "label": "Flight", "duration": _hours(hours), "duration_hours": round(hours, 1),
                "fare_min": lo, "fare_max": hi,
                "detail": "{} ({}) → {} ({}), economy.{}".format(
                    oa[1], oa[0], da[1], da[0],
                    "" if da[1].lower() in destination.lower() else " Nearest airport to {}.".format(destination)),
                "links": [
                    _link("Google Flights", "https://www.google.com/travel/flights?" + urlencode(
                        {"q": "Flights from {} to {} on {}".format(oa[0], da[0], when.isoformat())}), True),
                    _link("Skyscanner", "https://www.skyscanner.co.in/transport/flights/{}/{}/{}/".format(oa[0].lower(), da[0].lower(), yymmdd), True),
                    _link("MakeMyTrip", "https://www.makemytrip.com/flight/search?" + urlencode(
                        {"itinerary": "{}-{}-{}".format(oa[0], da[0], ddmmyyyy), "tripType": "O",
                         "paxType": "A-1_C-0_I-0", "intl": "false", "cabinClass": "E"}), True),
                    _link("ixigo", "https://www.ixigo.com/search/result/flight?" + urlencode(
                        {"from": oa[0], "to": da[0], "date": when.strftime("%d%m%Y"), "adults": 1, "children": 0,
                         "infants": 0, "class": "e"}), True),
                ],
            })
        else:
            missing = origin if not oa else destination
            modes.append({
                "mode": "flight", "label": "Flight", "unavailable": True,
                "detail": "No airport we know of serves {} — try train or bus.".format(missing), "links": [],
            })

    if 60 <= km <= 2600:
        hours = rail_km / 55 + 0.5
        modes.append({
            "mode": "train", "label": "Train", "duration": _hours(hours), "duration_hours": round(hours, 1),
            "fare_min": _r(max(120, 60 + 0.42 * rail_km)), "fare_max": _r(max(450, 450 + 1.65 * rail_km)),
            "detail": "Sleeper class at the low end, 2-tier AC at the high end. Book early — popular trains fill up weeks ahead.",
            "classes": [
                {"name": "Sleeper", "fare": _r(max(120, 60 + 0.42 * rail_km))},
                {"name": "3A (AC 3-tier)", "fare": _r(max(300, 250 + 1.1 * rail_km))},
                {"name": "2A (AC 2-tier)", "fare": _r(max(450, 450 + 1.65 * rail_km))},
            ],
            "links": [
                _link("Trains on this route", google("trains from {} to {}".format(o_name, d_name)), True),
                _link("IRCTC", "https://www.irctc.co.in/nget/train-search", False),
                _link("ixigo Trains", "https://www.ixigo.com/trains", False),
                _link("ConfirmTkt", "https://www.confirmtkt.com/", False),
            ],
        })

    if road_km <= 1300:
        hours = road_km / 45
        modes.append({
            "mode": "bus", "label": "Bus", "duration": _hours(hours), "duration_hours": round(hours, 1),
            "fare_min": _r(max(150, 1.1 * road_km)), "fare_max": _r(max(400, 2.6 * road_km)),
            "detail": "Government buses at the low end, AC sleeper coaches at the high end." + (" Overnight sleepers save a hotel night." if hours > 7 else ""),
            "links": [
                _link("redBus", "https://www.redbus.in/bus-tickets/{}-to-{}".format(_slug(o_name), _slug(d_name)), True),
                _link("AbhiBus", "https://www.abhibus.com/", False),
                _link("Buses on this route", google("buses from {} to {}".format(o_name, d_name)), True),
            ],
        })

    if road_km <= 800:
        hours = road_km / 50
        modes.append({
            "mode": "cab", "label": "Cab / drive", "duration": _hours(hours), "duration_hours": round(hours, 1),
            "fare_min": _r(max(1500, 11 * road_km), 100), "fare_max": _r(max(2500, 16 * road_km), 100),
            "detail": "Outstation cab for the whole car (split it between friends), tolls extra. About {} km by road.".format(_r(road_km, 10)),
            "links": [
                _link("Route on Google Maps", "https://www.google.com/maps/dir/?" + urlencode(
                    {"api": 1, "origin": o_name, "destination": d_name, "travelmode": "driving"}, quote_via=quote), True),
                _link("Cabs on this route", google("outstation cab {} to {}".format(o_name, d_name)), True),
            ],
        })

    available = [m for m in modes if not m.get("unavailable")]
    if available:
        min(available, key=lambda m: m["fare_min"])["cheapest"] = True
        min(available, key=lambda m: m["duration_hours"])["fastest"] = True

    return {
        "origin": o_name,
        "destination": d_name,
        "distance_km": _r(km, 10),
        "date": when.isoformat(),
        "modes": modes,
        "disclaimer": DISCLAIMER,
    }
