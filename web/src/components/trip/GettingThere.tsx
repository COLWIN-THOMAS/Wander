'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { ArrowUpRight, BusFront, CarFront, Clock, Plane, TrainFront } from 'lucide-react';
import { useState } from 'react';
import { Button } from '../Button';
import { api } from '@/lib/api';
import { inr } from '@/lib/format';
import type { GettingThere as GT, TravelMode, TripDetail } from '@/lib/types';
import { ErrorState } from '@/components/ErrorState';
import { track } from '@/lib/track';

const ICON = { flight: Plane, train: TrainFront, bus: BusFront, cab: CarFront } as const;

function ModeCard({ m, index }: { m: TravelMode; index: number }) {
  const Icon = ICON[m.mode];
  return (
    <motion.article
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.07, duration: 0.7 }}
      className={`relative flex flex-col rounded-[28px] bg-surface p-6 ring-1 ${m.unavailable ? 'opacity-60 ring-line' : m.cheapest || m.fastest ? 'ring-2 ring-accent' : 'ring-line'}`}
    >
      <div className="flex items-start justify-between">
        <span className="grid size-12 place-items-center rounded-2xl bg-surface-2"><Icon className="size-6" strokeWidth={1.6} /></span>
        <div className="flex gap-1.5">
          {m.cheapest && <span className="rounded-full bg-accent-soft px-2.5 py-1 text-xs font-medium text-accent">Cheapest</span>}
          {m.fastest && <span className="rounded-full bg-sand/20 px-2.5 py-1 text-xs font-medium text-[#8a6a35]">Fastest</span>}
        </div>
      </div>
      <h3 className="mt-5 text-xl font-semibold tracking-[-0.03em]">{m.label}</h3>
      {m.unavailable ? (
        <p className="mt-2 text-sm text-ink-2">{m.detail}</p>
      ) : (
        <>
          <p className="mt-1 text-[26px] font-semibold tracking-[-0.04em] tabular-nums">
            {inr(m.fare_min!)}<span className="text-ink-3"> – </span>{inr(m.fare_max!)}
          </p>
          <p className="mt-1 inline-flex items-center gap-1.5 text-sm text-ink-2"><Clock className="size-3.5" /> about {m.duration}</p>
          <p className="mt-3 text-sm text-ink-2">{m.detail}</p>
          {m.classes && (
            <ul className="mt-3 space-y-1 text-sm">
              {m.classes.map((c) => (
                <li key={c.name} className="flex justify-between"><span className="text-ink-3">{c.name}</span><span className="tabular-nums">~{inr(c.fare)}</span></li>
              ))}
            </ul>
          )}
          <div className="mt-auto flex flex-wrap gap-2 pt-5">
            {m.links.map((l) => (
              <a
                key={l.name}
                href={l.url}
                onClick={() => track(m.mode === 'train' ? 'trains_clicked' : 'booking_clicked', { site: l.name, mode: m.mode })}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-9 items-center gap-1 rounded-full bg-surface-2 px-3.5 text-[13px] font-medium transition-colors hover:bg-ink hover:text-bg"
                title={l.prefilled ? 'Opens with your route filled in' : 'Opens the search page'}
              >
                {l.name} <ArrowUpRight className="size-3.5" />
              </a>
            ))}
          </div>
        </>
      )}
    </motion.article>
  );
}

export function GettingThere({ trip }: { trip: TripDetail }) {
  const qc = useQueryClient();
  const [origin, setOrigin] = useState(trip.origin ?? '');
  const saved = trip.origin;
  const compare = useQuery({
    queryKey: ['getting-there', trip.id, saved],
    queryFn: () => api<GT>(`/trips/${trip.id}/getting-there`),
    enabled: !!saved,
    staleTime: 3_600_000,
    retry: 0,
  });
  const save = useMutation({
    mutationFn: (o: string) => api(`/trips/${trip.id}/origin`, { method: 'PUT', body: { origin: o } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['trip', trip.id] }),
  });
  const target = (trip.cities ?? [trip.destination])[0];

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <h2 className="text-[28px] font-semibold tracking-[-0.035em]">Getting to {target}</h2>
          <p className="mt-1 max-w-xl text-ink-2">Flights, trains, buses and cabs side by side — then open any site to see today&apos;s live fares and book.</p>
        </div>
        <form
          onSubmit={(e) => { e.preventDefault(); if (origin.trim().length >= 2) save.mutate(origin.trim()); }}
          className="flex h-12 items-center gap-1 rounded-full bg-surface pl-5 pr-1.5 ring-1 ring-line focus-within:ring-2 focus-within:ring-accent"
        >
          <span className="text-sm text-ink-3">From</span>
          <input
            value={origin}
            onChange={(e) => setOrigin(e.target.value)}
            placeholder="Your city"
            aria-label="Starting city"
            maxLength={100}
            className="w-36 bg-transparent px-2 text-[15px] outline-none"
          />
          <Button type="submit" loading={save.isPending} disabled={origin.trim().length < 2 || origin.trim() === saved}>Compare</Button>
        </form>
      </div>

      {!saved ? (
        <div className="mt-8 rounded-[28px] border border-dashed border-line p-10 text-center">
          <p className="serif-accent text-3xl">Where are you starting from?</p>
          <p className="mt-2 text-ink-2">Type your city above and we&apos;ll lay out every way to get there.</p>
        </div>
      ) : compare.isPending ? (
        <div className="mt-8 grid gap-4 md:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="h-80 animate-pulse rounded-[28px] bg-surface-2" />)}</div>
      ) : compare.isError ? (
        <ErrorState className="mt-8" error={compare.error} onRetry={() => compare.refetch()} retrying={compare.isFetching} />
      ) : (
        <>
          <p className="mt-6 text-sm text-ink-3">{compare.data.origin} → {compare.data.destination} · about {compare.data.distance_km.toLocaleString('en-IN')} km as the crow flies</p>
          <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {compare.data.modes.map((m, i) => <ModeCard key={m.mode} m={m} index={i} />)}
          </div>
          <p className="mt-5 text-xs text-ink-3">{compare.data.disclaimer}</p>
        </>
      )}
    </div>
  );
}
