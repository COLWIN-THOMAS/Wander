'use client';

import { useQuery } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { Coffee, LocateFixed, MapPin, Moon, Sandwich, Star, UtensilsCrossed } from 'lucide-react';
import { useState } from 'react';
import { api, photoUrl } from '@/lib/api';
import type { FoodResponse, Meal, TripDetail } from '@/lib/types';
import { ErrorState } from '@/components/ErrorState';

const MEALS: { id: Meal; label: string; icon: React.ElementType }[] = [
  { id: 'breakfast', label: 'Breakfast', icon: Coffee },
  { id: 'lunch', label: 'Lunch', icon: UtensilsCrossed },
  { id: 'snacks', label: 'Evening snacks', icon: Sandwich },
  { id: 'dinner', label: 'Dinner', icon: Moon },
];

function mealNow(): Meal {
  const h = new Date().getHours();
  return h < 11 ? 'breakfast' : h < 16 ? 'lunch' : h < 19 ? 'snacks' : 'dinner';
}

export type Coords = { lat: number; lon: number };

export function FoodNearby({ trip, coords, onCoords }: { trip: TripDetail; coords: Coords | null; onCoords: (c: Coords) => void }) {
  const [meal, setMeal] = useState<Meal>(mealNow);
  const [locating, setLocating] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);
  const diet = trip.diet ?? 'any';

  const food = useQuery({
    queryKey: ['food', trip.id, meal, diet, coords?.lat.toFixed(3), coords?.lon.toFixed(3)],
    queryFn: () => {
      const q = new URLSearchParams({ meal, diet });
      if (coords) { q.set('lat', String(coords.lat)); q.set('lon', String(coords.lon)); }
      else q.set('destination', (trip.cities ?? [trip.destination])[0]);
      return api<FoodResponse>(`/places/food-nearby?${q}`);
    },
    staleTime: 600_000,
  });

  function locate() {
    if (!navigator.geolocation) { setGeoError("This browser can't share location."); return; }
    setLocating(true);
    setGeoError(null);
    navigator.geolocation.getCurrentPosition(
      (p) => { setLocating(false); onCoords({ lat: p.coords.latitude, lon: p.coords.longitude }); },
      () => { setLocating(false); setGeoError('Location was blocked — showing the best spots in ' + trip.destination + ' instead.'); },
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 300_000 },
    );
  }

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-[28px] font-semibold tracking-[-0.035em]">Good food near you</h2>
          <p className="mt-1 text-ink-2">
            {diet === 'veg' ? 'Pure-veg places only. ' : ''}
            {coords ? 'Around where you are right now.' : `Across ${trip.destination} — share your location for spots within walking distance.`}
          </p>
        </div>
        <button
          type="button"
          onClick={locate}
          disabled={locating}
          className={`inline-flex h-11 items-center gap-2 rounded-full px-5 text-[15px] font-medium transition-colors ${coords ? 'bg-accent-soft text-accent' : 'bg-ink text-bg'}`}
        >
          <LocateFixed className={`size-4 ${locating ? 'animate-spin' : ''}`} /> {coords ? 'Using your location' : locating ? 'Locating…' : 'Near me'}
        </button>
      </div>
      {geoError && <p className="mt-3 text-sm text-ink-3">{geoError}</p>}

      <div className="mt-6 flex flex-wrap gap-2" role="radiogroup" aria-label="Meal">
        {MEALS.map((m) => (
          <button key={m.id} type="button" role="radio" aria-checked={meal === m.id} onClick={() => setMeal(m.id)} className="relative inline-flex h-11 items-center gap-2 rounded-full px-4 text-[15px] font-medium">
            {meal === m.id && <motion.span layoutId="meal-pill" className="absolute inset-0 rounded-full bg-ink" transition={{ type: 'spring', stiffness: 400, damping: 34 }} />}
            <m.icon className={`relative size-4 ${meal === m.id ? 'text-bg' : 'text-ink-3'}`} />
            <span className={`relative ${meal === m.id ? 'text-bg' : 'text-ink'}`}>{m.label}</span>
          </button>
        ))}
      </div>

      {food.isPending ? (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map((i) => <div key={i} className="h-64 animate-pulse rounded-[24px] bg-surface-2" />)}</div>
      ) : food.isError ? (
        <ErrorState className="mt-6" error={food.error} onRetry={() => food.refetch()} retrying={food.isFetching} />
      ) : food.data.places.length === 0 ? (
        <p className="mt-6 rounded-[24px] bg-surface p-6 text-ink-2 ring-1 ring-line">Nothing well-rated found for this meal here. Try another meal or ask Ava.</p>
      ) : (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {food.data.places.map((p, i) => (
            <motion.a
              key={p.id}
              href={p.lat != null && p.lon != null
                ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(p.name)}&query_place_id=${encodeURIComponent(p.id)}`
                : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${p.name}, ${trip.destination}`)}`}
              target="_blank"
              rel="noopener noreferrer"
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05, duration: 0.6 }}
              className="group overflow-hidden rounded-[24px] bg-surface ring-1 ring-line transition-shadow hover:shadow-[0_24px_50px_-28px_rgba(0,0,0,0.35)]"
            >
              <div className="aspect-[16/10] overflow-hidden bg-surface-2">
                {p.photo ? (
                  // eslint-disable-next-line @next/next/no-img-element -- signed, short-lived URLs from our own API
                  <img src={photoUrl(p.photo)} alt="" loading="lazy" className="size-full object-cover transition-transform duration-1000 ease-out-expo group-hover:scale-105" />
                ) : <div className="grid size-full place-items-center text-ink-3"><UtensilsCrossed className="size-7" /></div>}
              </div>
              <div className="p-4">
                <div className="flex items-start justify-between gap-2">
                  <p className="font-semibold tracking-tight">{p.name}</p>
                  {p.rating != null && <span className="inline-flex shrink-0 items-center gap-1 text-sm"><Star className="size-3.5 fill-sand text-sand" />{p.rating.toFixed(1)}</span>}
                </div>
                <p className="mt-1 line-clamp-1 text-sm text-ink-3">{p.address}</p>
                <p className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-accent"><MapPin className="size-3.5" /> Directions{p.price_level ? <span className="ml-2 font-normal text-ink-3">· {p.price_level}</span> : null}</p>
              </div>
            </motion.a>
          ))}
        </div>
      )}
    </div>
  );
}
