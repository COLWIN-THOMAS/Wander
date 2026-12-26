'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowUp, BedDouble, Car, Check, CloudRain, CloudSun, Cloud, CloudFog, CloudLightning, Landmark, Loader2, MapPin, Plus, Shuffle, Snowflake, Sparkles, Sun, UtensilsCrossed, X } from 'lucide-react';
import { useCallback, useMemo, useState } from 'react';
import { api } from '@/lib/api';
import { DAYPARTS, slotOf, todayIso } from '@/lib/dayparts';
import { inr, mapsUrl, shortDate } from '@/lib/format';
import type { Day, DayForecast, ExpenseLogResponse, ItineraryItem, RainRisk, TripDetail, VisitResult, Weather } from '@/lib/types';
import type { Notify } from '@/lib/notice';
import { askAva } from './AvaDrawer';
import { DayMap, type Pin } from './DayMap';
import { PlacePhoto } from './PlacePhoto';
import { PlanChecks } from './PlanChecks';
import { BuildBanner } from './BuildBanner';

const WX = { sun: Sun, partly: CloudSun, cloud: Cloud, fog: CloudFog, rain: CloudRain, snow: Snowflake, storm: CloudLightning } as const;

const ICON = { hotel: BedDouble, restaurant: UtensilsCrossed, attraction: Landmark, transport: Car } as const;
const SPEND_CATEGORY = { hotel: 'stay', restaurant: 'food', attraction: 'activity', transport: 'transport' } as const;
const SWAP_REASONS = [
  { label: 'Just swap', reason: undefined },
  { label: 'Cheaper', reason: 'Something cheaper' },
  { label: 'Less crowded', reason: 'Somewhere quieter and less crowded' },
  { label: 'Something different', reason: 'A different kind of place from this one' },
] as const;
const FOODY = /food|eat|lunch|dinner|breakfast|brunch|caf[eé]|restaurant|snack|chai|coffee|street|thali|dessert|sweet/i;

type EditResult = { days: Day[]; old_place?: string; new_place?: string; removed?: string; added?: string; undo?: Record<string, unknown> };

function useRefreshTrip(tripId: string) {
  const qc = useQueryClient();
  return useCallback((days?: Day[]) => {
    if (days) qc.setQueryData<TripDetail>(['trip', tripId], (old) => (old ? { ...old, days } : old));
    void qc.invalidateQueries({ queryKey: ['trip', tripId] });
    void qc.invalidateQueries({ queryKey: ['trips'] });
    void qc.invalidateQueries({ queryKey: ['rain', tripId] });
  }, [qc, tripId]);
}

function useEdit(tripId: string, onNotice: Notify) {
  const refresh = useRefreshTrip(tripId);
  const undo = (snap: Record<string, unknown>, name: string) => () => {
    api<EditResult>(`/itinerary/${tripId}/undo`, { method: 'POST', body: snap })
      .then((r) => { refresh(r.days); onNotice(`${name} is back on your plan.`); })
      .catch((e: unknown) => onNotice(e instanceof Error ? e.message : 'Couldn’t undo that. Please try again.'));
  };
  return useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: 'POST' | 'DELETE'; body?: unknown }) =>
      api<EditResult>(`/itinerary/${tripId}${path}`, { method, body, timeoutMs: 120_000 }),
    onSuccess: (r) => {
      const action = r.undo && (r.new_place ? { label: 'Undo', run: undo(r.undo, r.old_place ?? 'It') } : r.removed ? { label: 'Undo', run: undo(r.undo, r.removed) } : undefined);
      if (r.new_place) onNotice(`Swapped ${r.old_place} for ${r.new_place}.`, action);
      else if (r.removed) onNotice(`${r.removed} is off your plan. Enjoy the extra time.`, action);
      else if (r.added) onNotice(`Added ${r.added} to your day.`);
      refresh(r.days);
    },
  });
}

/** Stops are linked to their real place (for photos and map pins) once, in the background. */
function useLocate(trip: TripDetail) {
  const refresh = useRefreshTrip(trip.id);
  const pending = trip.days.flatMap((d) => d.items).filter((i) => i.category !== 'transport' && i.place_id == null).map((i) => i.id).sort().join(',');
  const q = useQuery({
    queryKey: ['locate', trip.id, pending],
    enabled: pending.length > 0,
    staleTime: Infinity,
    retry: 0,
    queryFn: async () => {
      const r = await api<{ located: number; days: Day[] }>(`/itinerary/${trip.id}/locate`, { method: 'POST', timeoutMs: 90_000 });
      refresh(r.days);
      return r.located;
    },
  });
  return q.isFetching;
}

const SLOT_ORDER = { morning: 0, afternoon: 1, evening: 2, night: 3 } as const;

/** The day's stops in visiting order, numbered; the stay gets its own pin. */
function dayPins(day: Day): Pin[] {
  const ordered = [...day.items].sort((a, b) => SLOT_ORDER[slotOf(a, day)] - SLOT_ORDER[slotOf(b, day)] || a.order_in_day - b.order_in_day);
  let n = 0;
  return ordered
    .filter((i) => i.category !== 'transport' && i.lat != null && i.lon != null)
    .map((i) => ({ id: i.id, name: i.place_name, lat: i.lat as number, lon: i.lon as number, hotel: i.category === 'hotel', n: i.category === 'hotel' ? null : ++n }));
}


function StopActions({ item, trip, onNotice }: { item: ItineraryItem; trip: TripDetail; onNotice: Notify }) {
  const [mode, setMode] = useState<'idle' | 'swap' | 'skip'>('idle');
  const edit = useEdit(trip.id, onNotice);
  if (edit.isPending) {
    const removing = edit.variables?.method === 'DELETE';
    return <span className="inline-flex h-8 items-center gap-1.5 px-2 text-[13px] text-ink-3"><Loader2 className="size-3.5 animate-spin" /> {removing ? 'Taking it off your plan…' : 'Finding something you’ll love…'}</span>;
  }
  const chip = 'inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-[13px] font-medium transition-colors';
  if (mode === 'swap') {
    return (
      <span className="flex flex-wrap items-center gap-1.5">
        {SWAP_REASONS.map((r) => (
          <button key={r.label} type="button" onClick={() => { setMode('idle'); edit.mutate({ path: `/items/${item.id}/swap`, method: 'POST', body: { reason: r.reason } }); }} className={`${chip} bg-accent-soft text-accent hover:bg-accent-soft/70`}>
            {r.label}
          </button>
        ))}
        <button type="button" onClick={() => setMode('idle')} aria-label="Cancel" className="grid size-8 place-items-center rounded-full text-ink-3 hover:bg-ink/5"><X className="size-3.5" /></button>
      </span>
    );
  }
  if (mode === 'skip') {
    return (
      <span className="flex items-center gap-1.5 text-[13px]">
        <span className="text-ink-2">Take it off your plan?</span>
        <button type="button" onClick={() => { setMode('idle'); edit.mutate({ path: `/items/${item.id}`, method: 'DELETE' }); }} className={`${chip} bg-ink text-bg`}>Remove</button>
        <button type="button" onClick={() => setMode('idle')} className={`${chip} text-ink-2 hover:bg-ink/5`}>Keep</button>
      </span>
    );
  }
  return (
    <>
      <button type="button" onClick={() => setMode('swap')} className={`${chip} text-ink-2 ring-1 ring-inset ring-line hover:bg-ink/5`}>
        <Shuffle className="size-3.5" /> Swap
      </button>
      <button type="button" onClick={() => setMode('skip')} className={`${chip} px-2.5 text-ink-3 hover:bg-ink/5 hover:text-ink`}>
        <X className="size-3.5" /> Skip
      </button>
      {edit.isError && <span className="w-full text-[13px] text-danger">{edit.error.message}</span>}
    </>
  );
}

function AddStop({ trip, day, slot, onNotice }: { trip: TripDetail; day: Day; slot: string; onNotice: Notify }) {
  const [open, setOpen] = useState(false);
  const [wish, setWish] = useState('');
  const edit = useEdit(trip.id, onNotice);
  if (edit.isPending) {
    return <p className="flex items-center gap-1.5 px-5 pb-4 text-[13px] text-ink-3"><Loader2 className="size-3.5 animate-spin" /> Looking for the perfect spot…</p>;
  }
  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="mx-3 mb-3 flex w-[calc(100%-1.5rem)] items-center gap-2 rounded-2xl px-4 py-2.5 text-left text-[13px] text-ink-3 border border-dashed border-line transition-colors hover:bg-surface hover:text-ink">
        <Plus className="size-3.5" /> Add something
        {edit.isError && <span className="ml-auto text-danger">{edit.error.message}</span>}
      </button>
    );
  }
  const send = () => {
    const w = wish.trim();
    if (w.length < 2) return;
    setOpen(false);
    setWish('');
    edit.mutate({ path: `/days/${day.day_number}/add`, method: 'POST', body: { wish: w, time_slot: slot, category: FOODY.test(w) ? 'restaurant' : 'attraction' } });
  };
  return (
    <form onSubmit={(e) => { e.preventDefault(); send(); }} className="mx-3 mb-3 flex items-center gap-2 rounded-2xl bg-surface py-1.5 pl-4 pr-1.5 ring-2 ring-accent">
      <input
        autoFocus
        value={wish}
        onChange={(e) => setWish(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Escape') setOpen(false); }}
        maxLength={200}
        placeholder="A famous temple, street food, a sunset spot…"
        aria-label="What would you like to add?"
        className="min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-ink-3"
      />
      <button type="submit" disabled={wish.trim().length < 2} aria-label="Add" className="grid size-8 place-items-center rounded-full bg-ink text-bg disabled:opacity-30"><ArrowUp className="size-4" /></button>
    </form>
  );
}

function ChangeBar({ trip }: { trip: TripDetail }) {
  const [text, setText] = useState('');
  const ideas = ['Add a famous temple on Day 2', 'Make the last day slower', 'More street food, please'];
  const go = (t: string) => { if (t.trim()) { askAva(t.trim()); setText(''); } };
  return (
    <div className="mb-8 rounded-[26px] bg-surface p-4 ring-1 ring-line sm:p-5">
      <form onSubmit={(e) => { e.preventDefault(); go(text); }} className="flex items-center gap-3">
        <Sparkles className="size-5 shrink-0 text-accent" strokeWidth={1.75} />
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={300}
          placeholder={`Anything you’d change about ${trip.destination}? Just say it.`}
          aria-label="Tell Ava what to change"
          className="min-w-0 flex-1 bg-transparent text-[16px] outline-none placeholder:text-ink-3"
        />
        <button type="submit" disabled={!text.trim()} aria-label="Send to Ava" className="grid size-10 shrink-0 place-items-center rounded-full bg-ink text-bg transition-opacity disabled:opacity-25"><ArrowUp className="size-[18px]" /></button>
      </form>
      <div className="mt-3 flex flex-wrap gap-2 pl-8">
        {ideas.map((i) => (
          <button key={i} type="button" onClick={() => go(i)} className="rounded-full bg-surface-2 px-3 py-1.5 text-[13px] text-ink-2 transition-colors hover:text-ink">{i}</button>
        ))}
      </div>
    </div>
  );
}

function SpendInput({ item, tripId, people, onNotice }: { item: ItineraryItem; tripId: string; people: string[]; onNotice: (m: string) => void }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState('');
  const [payer, setPayer] = useState('You');
  const log = useMutation({
    mutationFn: (amount: number) => api<ExpenseLogResponse>(`/tracker/${tripId}/expense`, {
      method: 'POST', body: { amount, category: SPEND_CATEGORY[item.category], itinerary_item_id: item.id, paid_by: payer },
    }),
    onSuccess: (res) => {
      setOpen(false);
      setValue('');
      if (res.itinerary_notice?.message) onNotice(res.itinerary_notice.message);
      void qc.invalidateQueries({ queryKey: ['trip', tripId] });
      void qc.invalidateQueries({ queryKey: ['trips'] });
      void qc.invalidateQueries({ queryKey: ['split', tripId] });
      void qc.invalidateQueries({ queryKey: ['expenses', tripId] });
    },
  });
  const amount = Number(value);
  const valid = Number.isFinite(amount) && amount > 0 && amount < 10_000_000;

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-[13px] font-medium transition-colors ${
          item.actual_cost > 0 ? 'bg-accent-soft text-accent hover:bg-accent-soft/70' : 'text-ink-2 ring-1 ring-inset ring-line hover:bg-ink/5'
        }`}
      >
        {item.actual_cost > 0 ? <>Spent {inr(item.actual_cost)} <Plus className="size-3.5" /></> : <><Plus className="size-3.5" /> Add spend</>}
      </button>
    );
  }
  return (
    <form
      onSubmit={(e) => { e.preventDefault(); if (valid) log.mutate(amount); }}
      className="inline-flex h-9 items-center gap-1 rounded-full bg-surface pl-3 pr-1 ring-2 ring-accent"
    >
      <span className="text-sm text-ink-3">₹</span>
      <input
        autoFocus
        inputMode="decimal"
        value={value}
        onChange={(e) => setValue(e.target.value.replace(/[^\d.]/g, ''))}
        onKeyDown={(e) => { if (e.key === 'Escape') setOpen(false); }}
        aria-label={`Amount spent at ${item.place_name}`}
        placeholder={String(Math.round(item.estimated_cost) || '')}
        className="w-20 bg-transparent text-[15px] tabular-nums outline-none"
      />
      {people.length > 1 && (
        <select value={payer} onChange={(e) => setPayer(e.target.value)} aria-label="Who paid" className="h-7 rounded-full bg-surface-2 px-2 text-[13px] outline-none">
          {people.map((p) => <option key={p} value={p}>{p === 'You' ? 'You paid' : `${p} paid`}</option>)}
        </select>
      )}
      <button type="submit" disabled={!valid || log.isPending} className="h-7 rounded-full bg-ink px-3 text-[13px] font-medium text-bg disabled:opacity-30">
        {log.isPending ? 'Saving…' : 'Save'}
      </button>
    </form>
  );
}

function ItemRow({ item, trip, day, onNotice, editable, n }: { item: ItineraryItem; trip: TripDetail; day: Day; onNotice: Notify; editable: boolean; n?: number | null }) {
  const qc = useQueryClient();
  const Icon = ICON[item.category];
  const toggle = useMutation({
    mutationFn: (visited: boolean) => api<VisitResult>(`/tracker/${trip.id}/visit`, { method: 'POST', body: { itinerary_item_id: item.id, visited } }),
    onSuccess: (res) => {
      if (res.itinerary_notice?.message) onNotice(res.itinerary_notice.message);
      void qc.invalidateQueries({ queryKey: ['trip', trip.id] });
      void qc.invalidateQueries({ queryKey: ['trips'] });
    },
  });
  const visited = toggle.isPending ? !!toggle.variables : item.visited;
  return (
    <li id={`stop-${item.id}`} className="group flex scroll-mt-28 items-start gap-3.5 rounded-2xl bg-surface px-4 py-3.5 ring-1 ring-line transition-shadow hover:shadow-[0_12px_30px_-18px_rgba(0,0,0,0.3)]">
      <button
        type="button"
        onClick={() => toggle.mutate(!item.visited)}
        disabled={toggle.isPending}
        aria-pressed={visited}
        aria-label={visited ? `Mark ${item.place_name} as not done` : `Mark ${item.place_name} as done`}
        className={`mt-0.5 grid size-7 shrink-0 place-items-center rounded-full ring-1 ring-inset transition-colors ${visited ? 'bg-accent text-accent-ink ring-accent' : 'ring-line hover:ring-ink/30'}`}
      >
        <AnimatePresence>{visited && <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} exit={{ scale: 0 }}><Check className="size-4" strokeWidth={2.75} /></motion.span>}</AnimatePresence>
      </button>
      <PlacePhoto photo={item.photo} author={item.photo_author} n={n} />
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className={`flex items-center gap-2 font-medium tracking-tight ${visited ? 'text-ink-3 line-through decoration-ink-3/40' : ''}`}>
              <Icon className="size-4 shrink-0 text-ink-3" strokeWidth={1.75} />
              <span className="line-clamp-2">{item.category === 'hotel' ? `Stay · ${item.place_name}` : item.place_name}</span>
            </p>
            {item.notes && <p className="mt-0.5 text-sm text-ink-2">{item.notes}</p>}
          </div>
          <span className="shrink-0 text-sm tabular-nums text-ink-2">{item.estimated_cost > 0 ? inr(item.estimated_cost) : 'Free'}</span>
        </div>
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          <SpendInput item={item} tripId={trip.id} people={['You', ...(trip.companions ?? [])]} onNotice={onNotice} />
          {item.category !== 'transport' && (
            <a href={mapsUrl(item.place_name, day.city ?? trip.destination)} target="_blank" rel="noopener noreferrer" className="inline-flex h-8 items-center gap-1 rounded-full px-2.5 text-[13px] text-ink-3 transition-colors hover:bg-ink/5 hover:text-ink">
              <MapPin className="size-3.5" /> Map
            </a>
          )}
          {editable && !visited && (item.category === 'restaurant' || item.category === 'attraction') && <StopActions item={item} trip={trip} onNotice={onNotice} />}
          {item.estimated_cost > 0 && <PriceReport item={item} trip={trip} onNotice={onNotice} />}
        </div>
      </div>
    </li>
  );
}

function plannedOn(iso: string) {
  return `on ${new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}`;
}

/** "Price wrong?": tell us what it really costs, so estimates get better for everyone. */
function PriceReport({ item, trip, onNotice }: { item: ItineraryItem; trip: TripDetail; onNotice: Notify }) {
  const [sent, setSent] = useState(false);
  async function report() {
    const v = window.prompt(`What does ${item.place_name} really cost${(trip.travellers ?? 1) > 1 ? ' for your group' : ''}? (₹, leave empty if you’re not sure)`, '');
    if (v === null) return;
    const actual = Number(v.replace(/[^\d.]/g, ''));
    try {
      await api(`/itinerary/${trip.id}/items/${item.id}/price-report`, { method: 'POST', body: { actual: v.trim() && Number.isFinite(actual) ? actual : null } });
      setSent(true);
      onNotice('Thanks - that helps us price things better.');
    } catch (e) { onNotice(e instanceof Error ? e.message : 'Could not send that.'); }
  }
  if (sent) return <span className="h-8 px-2.5 text-[13px] leading-8 text-ink-3">Thanks!</span>;
  return <button type="button" onClick={report} className="inline-flex h-8 items-center rounded-full px-2.5 text-[13px] text-ink-3 transition-colors hover:bg-ink/5 hover:text-ink">Price wrong?</button>;
}

function DayPills({ days, index, onPick, forecast, multiCity, pending = [] }: {
  days: Day[]; index: number; onPick: (i: number) => void; forecast: Map<number, DayForecast>; multiCity: boolean;
  /** days of a long trip still being planned (or that failed), shown greyed out after the ready ones */
  pending?: { day: number; base: string; failed: boolean }[];
}) {
  const today = todayIso();
  return (
    <div className="-mx-6 overflow-x-auto px-6 pb-1 sm:mx-0 sm:px-0">
      <div className="flex w-max gap-2" role="tablist" aria-label="Days">
        {days.map((d, i) => (
          <button
            key={d.id}
            role="tab"
            aria-selected={i === index}
            onClick={() => onPick(i)}
            className="relative h-14 rounded-2xl px-5 text-left"
          >
            {i === index && <motion.span layoutId="day-pill" className="absolute inset-0 rounded-2xl bg-ink" transition={{ type: 'spring', stiffness: 400, damping: 34 }} />}
            <span className={`relative block text-[15px] font-semibold tracking-tight ${i === index ? 'text-bg' : 'text-ink'}`}>
              Day {d.day_number}{d.date === today && <span className="ml-1.5 inline-block size-1.5 rounded-full bg-sand align-middle" />}
            </span>
            <span className={`relative flex items-center gap-1.5 text-xs ${i === index ? 'text-bg/60' : 'text-ink-3'}`}>
              {(() => { const f = forecast.get(d.day_number); if (!f) return null; const W = WX[f.icon]; return <><W className="size-3.5" />{Math.round(f.temp_max)}°{' · '}</>; })()}
              {multiCity && d.city ? d.city : d.date ? shortDate(d.date) : `${d.items.length} stops`}
            </span>
          </button>
        ))}
        {pending.map((p) => (
          <div key={`p${p.day}`} aria-disabled="true" className="relative h-14 rounded-2xl px-5 text-left opacity-60 ring-1 ring-dashed ring-line">
            <span className="block text-[15px] font-semibold tracking-tight text-ink-2">Day {p.day}</span>
            <span className="flex items-center gap-1.5 text-xs text-ink-3">
              {!p.failed && <Loader2 className="size-3 animate-spin" />}{p.base}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function RainBanner({ trip, risk, onNotice }: { trip: TripDetail; risk: RainRisk; onNotice: Notify }) {
  const qc = useQueryClient();
  const swap = useMutation({
    mutationFn: () => api<{ swapped: { old_place: string; new_place: string }[] }>(`/itinerary/${trip.id}/rain-swap`, { method: 'POST', body: { day_number: risk.day_number }, timeoutMs: 120_000 }),
    onSuccess: (r) => {
      onNotice(r.swapped.length ? `Swapped for indoor plans: ${r.swapped.map((s) => `${s.old_place} → ${s.new_place}`).join(', ')}` : 'Nothing needed swapping.');
      void qc.invalidateQueries({ queryKey: ['trip', trip.id] });
      void qc.invalidateQueries({ queryKey: ['rain', trip.id] });
    },
  });
  return (
    <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} className="mt-5 flex flex-wrap items-center gap-4 rounded-[22px] bg-[#e7eef6] px-5 py-4 text-[#1b2c40] dark:bg-[#18222e] dark:text-[#d4e3f3]">
      <CloudRain className="size-6 shrink-0" />
      <p className="min-w-0 flex-1 text-[15px]">
        <span className="font-semibold">{risk.probability}% chance of rain on Day {risk.day_number}.</span>{' '}
        {risk.outdoor_items.slice(0, 3).join(', ')} {risk.outdoor_items.length === 1 ? 'is' : 'are'} outdoors.
      </p>
      <button type="button" onClick={() => swap.mutate()} disabled={swap.isPending} className="h-10 rounded-full bg-[#1b2c40] px-4 text-sm font-medium text-white disabled:opacity-60 dark:bg-[#d4e3f3] dark:text-[#18222e]">
        {swap.isPending ? 'Finding indoor plans…' : 'Swap for indoor plans'}
      </button>
      {swap.isError && <p className="w-full text-sm text-danger">{swap.error.message}</p>}
    </motion.div>
  );
}

function focusStop(id: string) {
  const el = document.getElementById(`stop-${id}`);
  if (!el) return;
  el.scrollIntoView({ behavior: 'smooth', block: 'center' });
  el.classList.remove('flash');
  void el.offsetWidth; // restart the animation
  el.classList.add('flash');
}

export function DayPlan({ trip, onNotice }: { trip: TripDetail; onNotice: Notify }) {
  const today = todayIso();
  const weather = useQuery({ queryKey: ['weather', trip.id], queryFn: () => api<Weather>(`/weather/${trip.id}`), staleTime: 1_800_000, retry: 0 });
  const rain = useQuery({ queryKey: ['rain', trip.id], queryFn: () => api<{ days: RainRisk[] }>(`/itinerary/${trip.id}/rain-risk`), staleTime: 1_800_000, retry: 0 });
  const forecast = new Map((weather.data?.days ?? []).map((f) => [f.day_number, f]));
  const multiCity = (trip.cities?.length ?? 0) > 1;
  const todayIndex = trip.days.findIndex((d) => d.date === today);
  const [index, setIndex] = useState(todayIndex >= 0 ? todayIndex : 0);
  const day = trip.days[Math.min(index, trip.days.length - 1)];
  const locating = useLocate(trip);
  const pins = useMemo(() => (day ? dayPins(day) : []), [day]);
  const numbers = useMemo(() => new Map(pins.map((p) => [p.id, p.n])), [pins]);
  if (!day) return <p className="py-16 text-center text-ink-2">This trip has no days planned yet.</p>;

  const stay = day.items.find((i) => i.category === 'hotel');
  // autos, metro, a cab: how you move between stops, shown once for the day - not as an evening "stop"
  const getting = day.items.filter((i) => i.category === 'transport');
  const editable = !day.date || day.date >= today;
  return (
    <div>
      <ChangeBar trip={trip} />
      <PlanChecks trip={trip} />
      <BuildBanner trip={trip} />
      <DayPills days={trip.days} index={index} onPick={setIndex} forecast={forecast} multiCity={multiCity}
        pending={(trip.build?.segments ?? []).filter((s) => s.status !== 'ready' && !trip.days.some((d) => d.day_number === s.from_day))
          .flatMap((s) => Array.from({ length: s.days }, (_, k) => ({ day: s.from_day + k, base: s.base, failed: s.status === 'failed' })))} />
      <div className="mt-6 flex items-baseline justify-between">
        <p className="text-sm text-ink-2">
          Day total <span className="font-medium text-ink tabular-nums">{inr(day.estimated_total)}</span>
          {day.spend_so_far > 0 && <> · spent <span className="font-medium text-accent tabular-nums">{inr(day.spend_so_far)}</span></>}
          <span className="ml-1.5 text-ink-3" title="Prices come from public data and AI estimates - check before you book.">· estimated {plannedOn(trip.created_at)}</span>
        </p>
        {stay && <p className="hidden truncate text-sm text-ink-3 sm:block">Staying at: {stay.place_name}</p>}
      </div>
      {(() => { const f = forecast.get(day.day_number); return f ? <p className="mt-1 text-sm text-ink-3">{f.condition}, {Math.round(f.temp_min)}–{Math.round(f.temp_max)}°C · {f.advisory}</p> : null; })()}
      {(pins.length > 0 || locating) && <DayMap pins={pins} onPick={focusStop} locating={locating} />}
      {rain.data?.days.filter((r) => r.day_number === day.day_number).map((r) => <RainBanner key={r.day_number} trip={trip} risk={r} onNotice={onNotice} />)}
      <AnimatePresence mode="wait">
        <motion.div
          key={day.id}
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={{ duration: 0.45 }}
          className="mt-5 grid gap-5 lg:grid-cols-2"
        >
          {getting.length > 0 && (
            <section className="rounded-[22px] bg-surface-2/60 px-3 pb-1 pt-3 ring-1 ring-line lg:col-span-2" aria-label="Getting around">
              <p className="px-2 text-xs font-semibold uppercase tracking-[0.14em] text-ink-3">Getting around</p>
              <ul className="space-y-2 py-2">{getting.map((it) => <ItemRow key={it.id} item={it} trip={trip} day={day} onNotice={onNotice} editable={editable} n={null} />)}</ul>
            </section>
          )}
          {DAYPARTS.map((p) => {
            const items = day.items.filter((i) => i.category !== 'transport' && slotOf(i, day) === p.slot).sort((a, b) => Number(b.category === 'hotel') - Number(a.category === 'hotel') || a.order_in_day - b.order_in_day);
            return (
              <section key={p.slot} className="overflow-hidden rounded-[26px] bg-surface-2/60 ring-1 ring-line">
                <header className={`relative flex items-center justify-between px-5 py-4 ${p.dark ? 'text-white' : 'text-[#14130f]'}`} style={{ background: p.gradient }}>
                  <div>
                    <h3 className="text-lg font-semibold tracking-[-0.03em]">{p.label}</h3>
                    <p className={`text-xs ${p.dark ? 'text-white/65' : 'text-[#14130f]/60'}`}>{p.hours}</p>
                  </div>
                  <span className={`text-sm tabular-nums ${p.dark ? 'text-white/80' : 'text-[#14130f]/70'}`}>
                    {inr(items.reduce((s, i) => s + i.estimated_cost, 0))}
                  </span>
                </header>
                {items.length ? (
                  <ul className="space-y-2 p-3">{items.map((it) => <ItemRow key={it.id} item={it} trip={trip} day={day} onNotice={onNotice} editable={editable} n={numbers.get(it.id)} />)}</ul>
                ) : (
                  <p className="px-5 pb-3 pt-6 text-sm text-ink-3">Free time — wander, rest, or add something you’d love.</p>
                )}
                {editable && <AddStop trip={trip} day={day} slot={p.slot} onNotice={onNotice} />}
              </section>
            );
          })}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
