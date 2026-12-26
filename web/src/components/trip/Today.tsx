'use client';

import { useMutation, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { Check, Navigation, PartyPopper } from 'lucide-react';
import { api } from '@/lib/api';
import { DAYPARTS, slotOf, todayIso } from '@/lib/dayparts';
import type { Notify } from '@/lib/notice';
import type { Day, ItineraryItem, TripDetail, VisitResult } from '@/lib/types';
import { PlacePhoto } from './PlacePhoto';

const ORDER = { morning: 0, afternoon: 1, evening: 2, night: 3 } as const;

function directions(item: ItineraryItem, city: string) {
  const to = item.lat != null && item.lon != null ? `${item.lat},${item.lon}` : `${item.place_name}, ${city}`;
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(to)}`;
}

/** On a travel day: what's next, how to get there, and one tap to tick it off. */
export function Today({ trip, onNotice }: { trip: TripDetail; onNotice: Notify }) {
  const qc = useQueryClient();
  const day: Day | undefined = trip.days.find((d) => d.date === todayIso());
  const done = useMutation({
    mutationFn: (item: ItineraryItem) => api<VisitResult>(`/tracker/${trip.id}/visit`, { method: 'POST', body: { itinerary_item_id: item.id, visited: true } }),
    // tick it off on screen straight away; the server confirms in the background
    onMutate: async (item) => {
      await qc.cancelQueries({ queryKey: ['trip', trip.id] });
      const before = qc.getQueryData<TripDetail>(['trip', trip.id]);
      qc.setQueryData<TripDetail>(['trip', trip.id], (old) => old && {
        ...old, days: old.days.map((d) => ({ ...d, items: d.items.map((i) => (i.id === item.id ? { ...i, visited: true } : i)) })),
      });
      return { before };
    },
    onError: (_e, _item, ctx) => { if (ctx?.before) qc.setQueryData(['trip', trip.id], ctx.before); },
    onSuccess: (res, item) => {
      onNotice(res.itinerary_notice?.message ?? `${item.place_name}: done. On to the next one.`);
      void qc.invalidateQueries({ queryKey: ['trip', trip.id] });
      void qc.invalidateQueries({ queryKey: ['trips'] });
    },
  });
  if (!day) return null;

  const stops = day.items
    .filter((i) => i.category !== 'transport')
    .sort((a, b) => ORDER[slotOf(a, day)] - ORDER[slotOf(b, day)] || a.order_in_day - b.order_in_day);
  const left = stops.filter((i) => !i.visited);
  const next = left[0];
  const after = left.slice(1, 4);
  const city = day.city ?? trip.destination;
  const part = next ? DAYPARTS.find((p) => p.slot === slotOf(next, day)) : null;

  return (
    <section aria-label="Today" className="mb-8 overflow-hidden rounded-[28px] bg-night text-white shadow-[0_30px_80px_-40px_rgba(0,0,0,0.6)]">
      <div className="flex items-center justify-between px-6 pt-5">
        <p className="flex items-center gap-2 text-[13px] font-semibold uppercase tracking-[0.14em] text-sand">
          <span className="relative flex size-2"><span className="absolute inset-0 animate-ping rounded-full bg-sand opacity-60" /><span className="relative size-2 rounded-full bg-sand" /></span>
          Today · Day {day.day_number}{day.city ? ` in ${day.city}` : ''}
        </p>
        <p className="text-[13px] tabular-nums text-white/55">{stops.length - left.length} of {stops.length} done</p>
      </div>
      <div className="mx-6 mt-3 h-1 overflow-hidden rounded-full bg-white/10">
        <motion.div className="h-full rounded-full bg-sand" animate={{ width: `${stops.length ? ((stops.length - left.length) / stops.length) * 100 : 0}%` }} />
      </div>

      <AnimatePresence mode="wait">
        {next ? (
          <motion.div key={next.id} initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -24 }} transition={{ duration: 0.35 }} className="flex gap-4 px-6 pb-5 pt-5">
            <PlacePhoto photo={next.photo} author={next.photo_author} />
            <div className="min-w-0 flex-1">
              <p className="text-[13px] text-white/55">Next{part ? ` · ${part.label.toLowerCase()}, ${part.hours}` : ''}</p>
              <p className="mt-0.5 text-[22px] font-semibold leading-tight tracking-tight">{next.category === 'hotel' ? `Check in: ${next.place_name}` : next.place_name}</p>
              {next.notes && <p className="mt-1 text-[15px] text-white/70">{next.notes}</p>}
              <div className="mt-4 flex flex-wrap gap-2">
                <a href={directions(next, city)} target="_blank" rel="noopener noreferrer" className="inline-flex h-11 items-center gap-2 rounded-full bg-white px-5 text-[15px] font-semibold text-[#0b0d0c] transition-transform active:scale-[0.97]">
                  <Navigation className="size-4" /> Directions
                </a>
                <button type="button" onClick={() => done.mutate(next)} disabled={done.isPending} className="inline-flex h-11 items-center gap-2 rounded-full bg-white/12 px-5 text-[15px] font-medium ring-1 ring-white/20 transition-colors hover:bg-white/20 disabled:opacity-50">
                  <Check className="size-4" /> I’m done
                </button>
              </div>
            </div>
          </motion.div>
        ) : (
          <motion.div key="all-done" initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex items-center gap-4 px-6 pb-6 pt-5">
            <PartyPopper className="size-8 text-sand" />
            <div>
              <p className="text-[20px] font-semibold tracking-tight">That’s everything for today.</p>
              <p className="text-white/60">Rest up. Tomorrow’s plan is below whenever you want a peek.</p>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {after.length > 0 && (
        <p className="border-t border-white/10 px-6 py-3.5 text-[14px] text-white/60">
          <span className="text-white/40">Then </span>{after.map((i) => i.place_name).join(' · ')}
        </p>
      )}
      {done.isError && <p className="px-6 pb-4 text-sm text-[#ffb4a8]">{done.error.message}</p>}
    </section>
  );
}
