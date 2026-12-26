from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_owned_trip
from app.models.day import Day
from app.models.trip import Trip
from app.schemas.weather import WeatherResponse
from app.services import weather

router = APIRouter(prefix="/weather", tags=["weather"])


@router.get("/{trip_id}", response_model=WeatherResponse)
def trip_weather(trip: Trip = Depends(get_owned_trip), db: Session = Depends(get_db)):
    """Forecast for the trip's days at the destination, matched by calendar date (trips without dates: Day k = today + k-1).
    Multi-city trips get each day's forecast from that day's own city."""
    if not trip.cities or len(trip.cities) < 2:
        return weather.forecast_for(trip.destination, trip.days_count, start_date=trip.start_date)
    city_of = {d.day_number: d.city for d in db.query(Day).filter(Day.trip_id == trip.id).all()}
    merged, base = [], None
    for city in trip.cities:
        fc = weather.forecast_for(city, trip.days_count, start_date=trip.start_date)
        base = base or fc
        merged += [e for e in fc["days"] if (city_of.get(e["day_number"]) or "").lower() == city.lower()]
    return dict(base, destination=trip.destination, days=sorted(merged, key=lambda e: e["day_number"]))
