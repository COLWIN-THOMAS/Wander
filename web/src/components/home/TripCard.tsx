'use client';

import { useQueryClient } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { api } from '@/lib/api';
import Link from 'next/link';
import { photoFor } from '@/lib/places';
import type { TripDetail, TripSummary } from '@/lib/types';

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });

const PHASE: Record<TripSummary['phase'], { label: string; cls: string }> = {
  undated: { label: 'No dates yet', cls: 'bg-surface-2 text-ink-2' },
  upcoming: { label: 'Upcoming', cls: 'bg-accent-soft text-accent' },
  ongoing: { label: 'On the road', cls: 'bg-sand/20 text-[#8a6a35]' },
  completed: { label: 'Completed', cls: 'bg-surface-2 text-ink-3' },
};

// Each card shows its destination's real photo; places we don't have one for get their own tint instead.
const TINTS = [
  ['#f4d7b5', '#d99a6c'], ['#d6e7df', '#7fae98'], ['#e3dcf0', '#9a8cc2'],
  ['#f2d3d3', '#c98585'], ['#d5e3ef', '#7f9fbf'], ['#ece4c8', '#b8a265'],
];
function tint(s: string) {
  let h = 0;
  for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return TINTS[h % TINTS.length];
}

function dates(t: TripSummary) {
  if (!t.start_date) return `${t.days_count} ${t.days_count === 1 ? 'day' : 'days'}`;
  const f = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short' });
  const s = new Date(t.start_date + 'T00:00:00');
  const e = t.end_date ? new Date(t.end_date + 'T00:00:00') : null;
  return e ? `${f.format(s)} – ${f.format(e)}` : f.format(s);
}

export function TripCard({ trip, index }: { trip: TripSummary; index: number }) {
  const [a, b] = tint(trip.destination);
  const photo = photoFor(trip.destination);
  const qc = useQueryClient();
  // load the trip as soon as the pointer is on its way, so it opens without a wait
  const warm = () => { void qc.prefetchQuery({ queryKey: ['trip', trip.id], queryFn: () => api<TripDetail>(`/trips/${trip.id}`), staleTime: 30_000 }); };
  const used = trip.budget_total > 0 ? Math.min(1, trip.spend_total / trip.budget_total) : 0;
  const phase = PHASE[trip.phase];
  return (
    <motion.article
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.9, delay: 0.1 + index * 0.06 }}
      className="group overflow-hidden rounded-[26px] bg-surface ring-1 ring-line transition-[transform,box-shadow] duration-500 ease-out-expo hover:-translate-y-1 hover:shadow-[0_24px_60px_-30px_rgba(0,0,0,0.35)]"
    >
      <Link href={`/trip/${trip.id}`} className="block" aria-label={`Open ${trip.destination} trip`} onMouseEnter={warm} onFocus={warm} onTouchStart={warm}>
      <div className="relative aspect-[16/10] overflow-hidden" style={{ background: `linear-gradient(150deg, ${a}, ${b})` }}>
        {photo ? (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element -- small local photo */}
            <img src={photo.small} srcSet={`${photo.small} 1080w, ${photo.src} ${photo.width}w`} sizes="(min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw" alt="" loading="lazy" className="absolute inset-0 size-full object-cover transition-transform duration-[1400ms] ease-out-expo group-hover:scale-[1.06]" />
            <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/10 to-black/25" />
          </>
        ) : (
          <div className="absolute inset-0 transition-transform duration-1000 ease-out-expo group-hover:scale-105" style={{ background: `radial-gradient(80% 70% at 80% 10%, rgba(255,255,255,0.45), transparent 60%)` }} />
        )}
        <span className={`absolute left-4 top-4 rounded-full px-3 py-1 text-xs font-medium ${photo ? 'bg-black/35 text-white backdrop-blur-md' : phase.cls}`}>{phase.label}</span>
        <h3 className={`absolute bottom-4 left-5 right-5 truncate text-[30px] font-semibold tracking-[-0.04em] ${photo ? 'text-white [text-shadow:0_2px_20px_rgba(0,0,0,0.4)]' : 'text-[#14130f]'}`}>{trip.destination}</h3>
      </div>
      <div className="p-5">
        <div className="flex items-center justify-between text-sm text-ink-2">
          <span>{dates(trip)}</span>
          <span className="tabular-nums">{inr.format(trip.budget_total)} budget</span>
        </div>
        <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-surface-2">
          <div className="h-full rounded-full bg-accent transition-[width] duration-700" style={{ width: `${used * 100}%` }} />
        </div>
        <p className="mt-2 text-xs text-ink-3 tabular-nums">
          {inr.format(trip.spend_total)} spent · {trip.items_visited}/{trip.items_total} stops done
        </p>
      </div>
      </Link>
    </motion.article>
  );
}
