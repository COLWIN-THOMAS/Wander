'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { BedDouble, Check, ExternalLink, Images, Star, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Button } from '../Button';
import { api, photoUrl } from '@/lib/api';
import { inr } from '@/lib/format';
import type { PlaceDetail, StayOption, StaysResponse, TripDetail } from '@/lib/types';
import { ErrorState } from '@/components/ErrorState';
import { track } from '@/lib/track';

const SOURCE: Record<StayOption['price_source'], string> = {
  google: 'Price from Google',
  plan: 'Rate in your plan',
  estimate: 'Typical rate (estimate)',
  reported: 'What travellers paid',
};

function Rating({ value, count }: { value: number | null; count?: number | null }) {
  if (value == null) return null;
  return (
    <span className="inline-flex items-center gap-1 text-sm">
      <Star className="size-3.5 fill-sand text-sand" />
      <span className="font-medium">{value.toFixed(1)}</span>
      {count ? <span className="text-ink-3">({count.toLocaleString('en-IN')})</span> : null}
    </span>
  );
}

function useChooseStay(trip: TripDetail, city: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (s: StayOption) => api(`/trips/${trip.id}/stay`, { method: 'POST', body: { place_id: s.id, name: s.name, nightly_price: s.nightly_price, city } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['trip', trip.id] });
      void qc.invalidateQueries({ queryKey: ['stays', trip.id] });
      void qc.invalidateQueries({ queryKey: ['trips'] });
    },
  });
}

function StayDetail({ stay, nights, onClose, onChoose, onBook, choosing }: {
  stay: StayOption; nights: number; onClose: () => void; onChoose: () => void; onBook: () => void; choosing: boolean;
}) {
  const detail = useQuery({ queryKey: ['place', stay.id], queryFn: () => api<PlaceDetail>(`/places/detail/${stay.id}`), staleTime: 3_600_000 });
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', k);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.removeEventListener('keydown', k); document.body.style.overflow = prev; };
  }, [onClose]);
  const photos = detail.data?.photos.length ? detail.data.photos : stay.photos;
  return (
    <motion.div className="fixed inset-0 z-[90] flex items-end justify-center bg-black/50 backdrop-blur-sm sm:items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.div
        role="dialog"
        aria-modal="true"
        aria-label={stay.name}
        initial={{ y: 60, opacity: 0, scale: 0.98 }}
        animate={{ y: 0, opacity: 1, scale: 1 }}
        exit={{ y: 40, opacity: 0 }}
        transition={{ type: 'spring', stiffness: 260, damping: 30 }}
        onClick={(e) => e.stopPropagation()}
        className="max-h-[92dvh] w-full max-w-3xl overflow-y-auto rounded-t-[32px] bg-bg sm:rounded-[32px]"
      >
        <div className="relative">
          <div className="flex snap-x snap-mandatory gap-2 overflow-x-auto p-2">
            {photos.length ? photos.map((p, i) => (
              // eslint-disable-next-line @next/next/no-img-element -- signed, short-lived URLs from our own API
              <img key={p} src={photoUrl(p)} alt={`${stay.name} photo ${i + 1}`} className="h-72 w-[85%] shrink-0 snap-center rounded-[24px] object-cover sm:h-96" loading={i ? 'lazy' : 'eager'} />
            )) : <div className="grid h-72 w-full place-items-center rounded-[24px] bg-surface-2 text-ink-3"><BedDouble className="size-8" /></div>}
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="glass absolute right-5 top-5 grid size-10 place-items-center rounded-full ring-1 ring-line">
            <X className="size-5" />
          </button>
        </div>
        <div className="px-6 pb-8 pt-4 sm:px-8">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h3 className="text-[28px] font-semibold tracking-[-0.035em]">{stay.name}</h3>
              <div className="mt-1 flex flex-wrap items-center gap-3 text-ink-2">
                <Rating value={stay.rating} count={stay.rating_count} />
                {stay.address && <span className="text-sm">{stay.address}</span>}
              </div>
            </div>
            <div>
              <p className="text-2xl font-semibold tracking-[-0.03em] tabular-nums">{inr(stay.nightly_price)}<span className="text-base font-normal text-ink-3"> / night</span></p>
              <p className="text-xs text-ink-3">{SOURCE[stay.price_source]} · {inr(stay.nightly_price * nights)} for {nights} {nights === 1 ? 'night' : 'nights'}</p>
            </div>
          </div>
          {detail.data?.description && <p className="mt-5 text-ink-2">{detail.data.description}</p>}
          <div className="mt-6 flex flex-wrap gap-3">
            <Button variant="accent" size="lg" arrow onClick={onBook}>View & book</Button>
            {stay.over_budget_by > 0 && <p className="text-sm font-medium text-danger">Adds {inr(stay.over_budget_by)} over your budget</p>}
            {!stay.is_current && <Button variant="primary" size="lg" loading={choosing} onClick={onChoose}>Use this stay</Button>}
          </div>
          <h4 className="mt-10 text-lg font-semibold tracking-tight">What guests say</h4>
          {detail.isPending ? (
            <div className="mt-4 space-y-3">{[0, 1].map((i) => <div key={i} className="h-20 animate-pulse rounded-2xl bg-surface-2" />)}</div>
          ) : detail.data?.reviews.length ? (
            <ul className="mt-4 space-y-3">
              {detail.data.reviews.slice(0, 5).map((r, i) => (
                <li key={i} className="rounded-2xl bg-surface p-4 ring-1 ring-line">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium">{r.author_name ?? 'A guest'}</span>
                    <Rating value={r.rating} />
                  </div>
                  {r.text && <p className="mt-2 line-clamp-4 text-[15px] text-ink-2">{r.text}</p>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-ink-3">No reviews available right now.</p>
          )}
        </div>
      </motion.div>
    </motion.div>
  );
}

function StayCard({ stay, nights, onOpen, onChoose, onBook, choosing, index }: {
  stay: StayOption; nights: number; onOpen: () => void; onChoose: () => void; onBook: () => void; choosing: boolean; index: number;
}) {
  return (
    <motion.article
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.8, delay: index * 0.08 }}
      className={`group flex flex-col overflow-hidden rounded-[28px] bg-surface ring-1 transition-shadow duration-500 hover:shadow-[0_30px_60px_-30px_rgba(0,0,0,0.35)] ${stay.is_current ? 'ring-2 ring-accent' : 'ring-line'}`}
    >
      <button type="button" onClick={onOpen} className="relative aspect-[4/3] overflow-hidden bg-surface-2 text-left" aria-label={`See photos and reviews of ${stay.name}`}>
        {stay.photos[0] ? (
          // eslint-disable-next-line @next/next/no-img-element -- signed, short-lived URLs from our own API
          <img src={photoUrl(stay.photos[0])} alt="" className="size-full object-cover transition-transform duration-1000 ease-out-expo group-hover:scale-[1.06]" loading="lazy" />
        ) : <div className="grid size-full place-items-center text-ink-3"><BedDouble className="size-8" /></div>}
        <span className="glass absolute bottom-3 right-3 inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ring-1 ring-line"><Images className="size-3.5" /> {stay.photos.length || 'No'} photos · reviews</span>
        {stay.is_current && (
          <span className="absolute left-3 top-3 inline-flex items-center gap-1 rounded-full bg-accent px-3 py-1 text-xs font-medium text-accent-ink"><Check className="size-3.5" strokeWidth={2.5} /> Your stay</span>
        )}
      </button>
      <div className="flex flex-1 flex-col p-5">
        <div className="flex items-start justify-between gap-3">
          <h3 className="text-lg font-semibold leading-snug tracking-[-0.025em]">{stay.name}</h3>
          <Rating value={stay.rating} count={stay.rating_count} />
        </div>
        {stay.address && <p className="mt-1 line-clamp-1 text-sm text-ink-3">{stay.address}</p>}
        <div className="mt-4 flex items-end justify-between">
          <div>
            <p className="text-xl font-semibold tracking-[-0.03em] tabular-nums">{inr(stay.nightly_price)}<span className="text-sm font-normal text-ink-3"> / night</span></p>
            <p className="text-xs text-ink-3">{SOURCE[stay.price_source]} · {inr(stay.nightly_price * nights)} total</p>
            {stay.over_budget_by > 0 && <p className="mt-1 text-xs font-medium text-danger">Adds {inr(stay.over_budget_by)} over your budget</p>}
          </div>
        </div>
        <div className="mt-5 flex gap-2">
          <button type="button" onClick={onBook} className="inline-flex h-10 flex-1 items-center justify-center gap-1.5 rounded-full bg-ink text-[14px] font-medium text-bg transition-transform active:scale-[0.97]">
            View & book <ExternalLink className="size-3.5" />
          </button>
          {!stay.is_current && (
            <button type="button" onClick={onChoose} disabled={choosing} className="h-10 rounded-full px-4 text-[14px] font-medium ring-1 ring-inset ring-line transition-colors hover:bg-ink/5 disabled:opacity-40">
              {choosing ? 'Saving…' : 'Choose'}
            </button>
          )}
        </div>
      </div>
    </motion.article>
  );
}

export function Stays({ trip }: { trip: TripDetail }) {
  // Only cities where the plan actually spends a night — a day trip has nothing to book.
  const sleepCities = (trip.cities?.length ?? 0) > 1
    ? trip.cities!.filter((c) => trip.days.some((d) => d.city?.toLowerCase() === c.toLowerCase() && d.items.some((i) => i.category === 'hotel')))
    : [];
  const multi = sleepCities.length > 1;
  const [city, setCity] = useState<string | null>(sleepCities[0] ?? null);
  const stays = useQuery({
    queryKey: ['stays', trip.id, city],
    queryFn: () => api<StaysResponse>(`/trips/${trip.id}/stays${city ? `?city=${encodeURIComponent(city)}` : ''}`, { timeoutMs: 60_000 }),
    staleTime: 600_000,
    retry: 0,
  });
  const choose = useChooseStay(trip, city);
  const switcher = multi ? (
    <div className="mb-6 flex flex-wrap gap-2" role="tablist" aria-label="City">
      {sleepCities.map((c) => (
        <button key={c} role="tab" aria-selected={city === c} onClick={() => setCity(c)} className={`h-10 rounded-full px-4 text-[15px] font-medium ring-1 ring-inset ${city === c ? 'bg-ink text-bg ring-ink' : 'ring-line'}`}>{c}</button>
      ))}
    </div>
  ) : null;
  const [open, setOpen] = useState<StayOption | null>(null);

  // Opening the booking site also makes that stay the trip's stay. The window opens first, inside the click, so popup blockers allow it.
  const pick = (s: StayOption) => {
    if (s.over_budget_by > 0 && !window.confirm(`${s.name} adds ${inr(s.over_budget_by)} over your budget. Use it anyway?`)) return;
    choose.mutate(s);
  };
  const book = (s: StayOption) => {
    window.open(s.booking_url, '_blank', 'noopener,noreferrer');
    track('booking_clicked', { site: 'booking', destination: trip.destination });
    if (!s.is_current && s.over_budget_by === 0) choose.mutate(s); // an over-budget stay is only chosen on purpose
  };

  if (stays.isPending) {
    return (
      <div>
        {switcher}
        <div className="h-6 w-72 animate-pulse rounded-full bg-surface-2" />
        <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map((i) => <div key={i} className="h-[420px] animate-pulse rounded-[28px] bg-surface-2" />)}</div>
      </div>
    );
  }
  if (stays.isError) {
    return (
      <div>
        {switcher}
        <ErrorState error={stays.error} onRetry={() => stays.refetch()} retrying={stays.isFetching} />
      </div>
    );
  }
  const data = stays.data;
  return (
    <div>
      {switcher}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-[28px] font-semibold tracking-[-0.035em]">Where you&apos;ll stay{data.city ? ` in ${data.city}` : ''}</h2>
          <p className="mt-1 max-w-xl text-ink-2">
            Up to <span className="font-medium text-ink">{inr(data.nightly_budget)} a night</span> keeps the whole trip inside your budget.
            {data.nights === 1 ? 'That covers your one night left' : `One stay for all ${data.nights} nights`} — no packing and moving every day.
          </p>
        </div>
        {data.current_stay && <p className="text-sm text-ink-3">Now in your plan: <span className="font-medium text-ink">{data.current_stay}</span></p>}
      </div>
      {data.options.length ? (
        <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {data.options.map((s, i) => (
            <StayCard key={s.id ?? `plan-${s.name}`} stay={s} nights={data.nights} index={i} onOpen={() => setOpen(s)} onChoose={() => pick(s)} onBook={() => book(s)} choosing={choose.isPending && choose.variables?.id === s.id} />
          ))}
        </div>
      ) : (
        <p className="mt-8 rounded-[28px] bg-surface p-8 text-ink-2 ring-1 ring-line">No well-rated stays fit this budget right now. Ask Ava to raise the budget or shorten the trip.</p>
      )}
      {choose.isError && <p className="mt-4 text-sm text-danger">{choose.error.message}</p>}
      <AnimatePresence>
        {open && (
          <StayDetail
            stay={data.options.find((o) => o.id === open.id) ?? open}
            nights={data.nights}
            onClose={() => setOpen(null)}
            onChoose={() => pick(open)}
            onBook={() => book(open)}
            choosing={choose.isPending}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
