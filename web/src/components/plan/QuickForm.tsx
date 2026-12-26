'use client';

import { motion } from 'motion/react';
import { ArrowRight, CalendarDays, Leaf, Minus, Plus, Sparkles, Users } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { inr } from '@/lib/format';
import type { Diet, Slots } from '@/lib/types';
import type { Prefill } from '@/lib/planLink';

export type QuickFormValues = {
  destination: string;
  start_date: string | null;
  days_count: number;
  travellers: number;
  budget_total: number;
  preferences: string[];
  diet: Diet;
};

const POPULAR = ['Goa', 'Jaipur', 'Udaipur', 'Varanasi', 'Kerala', 'Rishikesh', 'Manali', 'Hampi'];
const INTERESTS = ['Food', 'Culture', 'History', 'Nature', 'Beaches', 'Adventure', 'Spiritual', 'Shopping', 'Nightlife', 'Relaxing'];
const BUDGETS = [10000, 20000, 35000, 60000];

function tomorrow() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function Stepper({ label, value, min, max, onChange, format }: { label: string; value: number; min: number; max: number; onChange: (n: number) => void; format: (n: number) => string }) {
  const btn = 'grid size-10 place-items-center rounded-full ring-1 ring-line transition-colors hover:bg-ink/5 disabled:opacity-30';
  return (
    <div className="flex items-center justify-between gap-3 rounded-2xl bg-surface px-4 py-3 ring-1 ring-line">
      <span className="text-[15px] font-medium">{label}</span>
      <div className="flex items-center gap-3">
        <button type="button" className={btn} onClick={() => onChange(value - 1)} disabled={value <= min} aria-label={`Fewer ${label.toLowerCase()}`}><Minus className="size-4" /></button>
        <span className="min-w-[5.5rem] text-center text-[15px] tabular-nums" aria-live="polite">{format(value)}</span>
        <button type="button" className={btn} onClick={() => onChange(value + 1)} disabled={value >= max} aria-label={`More ${label.toLowerCase()}`}><Plus className="size-4" /></button>
      </div>
    </div>
  );
}

const chip = (on: boolean) =>
  `h-9 rounded-full px-3.5 text-[14px] font-medium transition-colors ${on ? 'bg-ink text-bg' : 'bg-surface text-ink-2 ring-1 ring-inset ring-line hover:text-ink'}`;

/** Everything needed for a plan on one screen - for travellers who'd rather tap than chat. */
export function QuickForm({ onSubmit, onChange, busy, initial }: { onSubmit: (v: QuickFormValues) => void; onChange: (s: Slots) => void; busy: boolean; initial?: Prefill | null }) {
  const [destination, setDestination] = useState(initial?.destination ?? '');
  const [date, setDate] = useState('');
  const [undecided, setUndecided] = useState(false);
  const [days, setDays] = useState(initial?.days ?? 3);
  const [people, setPeople] = useState(initial?.travellers ?? 2);
  const [budget, setBudget] = useState(initial?.budget ? String(initial.budget) : '');
  const [prefs, setPrefs] = useState<string[]>(['Food', 'Culture']);
  const [diet, setDiet] = useState<Diet>('any');
  const [touched, setTouched] = useState(false);

  const amount = Number(budget);
  const validBudget = Number.isFinite(amount) && amount >= 1000;
  const validDest = destination.trim().length >= 2;
  const validDate = undecided || !!date;
  const ready = validDest && validBudget && validDate;
  const perPersonDay = validBudget ? amount / people / days : 0;

  const values = useMemo<QuickFormValues>(() => ({
    destination: destination.trim(), start_date: undecided ? null : date || null, days_count: days, travellers: people,
    budget_total: amount, preferences: prefs.map((p) => p.toLowerCase()), diet,
  }), [destination, undecided, date, days, people, amount, prefs, diet]);

  // fill the trip summary chips on the left as the form is filled in
  useEffect(() => {
    onChange({
      destination: validDest ? values.destination : undefined, budget_total: validBudget ? amount : undefined, days_count: days,
      start_date: undecided ? 'undecided' : date || undefined, preferences: values.preferences, diet, travellers: people,
    });
  }, [values, validDest, validBudget, amount, days, undecided, date, diet, people, onChange]);

  // start finding places as soon as where, budget and days are known, so building is quicker
  const warmed = useRef('');
  useEffect(() => {
    if (!validDest || !validBudget) return;
    const key = `${values.destination}|${amount}|${days}|${people}|${values.preferences.join(',')}`;
    const t = setTimeout(() => {
      if (warmed.current === key) return;
      warmed.current = key;
      api('/chat/prefetch', { method: 'POST', body: { destination: values.destination, budget_total: amount, days_count: days, travellers: people, preferences: values.preferences } }).catch(() => {});
    }, 900);
    return () => clearTimeout(t);
  }, [values, validDest, validBudget, amount, days, people]);

  const label = 'mb-2.5 block text-[13px] font-semibold uppercase tracking-[0.12em] text-ink-3';
  const field = 'h-14 w-full rounded-2xl bg-surface px-4 text-[17px] ring-1 ring-line outline-none transition-shadow placeholder:text-ink-3 focus:ring-2 focus:ring-accent';

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); setTouched(true); if (ready && !busy) onSubmit(values); }}
      className="mx-auto max-w-xl space-y-7 px-5 py-7 sm:px-8"
      noValidate
    >
      <div>
        <label htmlFor="qf-dest" className={label}>Where to?</label>
        <input id="qf-dest" value={destination} onChange={(e) => setDestination(e.target.value)} maxLength={100} placeholder="A city, a region, or two: Jaipur and Udaipur" className={field} autoComplete="off" />
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {POPULAR.map((p) => (
            <button key={p} type="button" onClick={() => setDestination(p)} className={chip(destination === p)}>{p}</button>
          ))}
        </div>
        {touched && !validDest && <p className="mt-2 text-sm text-danger">Tell us where you’re headed.</p>}
      </div>

      <div>
        <label htmlFor="qf-date" className={label}><CalendarDays className="mr-1.5 inline size-3.5 align-[-2px]" />When do you leave?</label>
        <div className="flex flex-wrap items-center gap-2">
          <input id="qf-date" type="date" min={tomorrow()} value={date} disabled={undecided} onChange={(e) => setDate(e.target.value)} className={`${field} flex-1 disabled:opacity-40 sm:max-w-[16rem]`} />
          <button type="button" onClick={() => setUndecided((u) => !u)} aria-pressed={undecided} className={chip(undecided)}>Not decided yet</button>
        </div>
        {touched && !validDate && <p className="mt-2 text-sm text-danger">Pick a date, or choose “Not decided yet”.</p>}
      </div>

      <div className="grid gap-2.5">
        <Stepper label="Days" value={days} min={1} max={30} onChange={setDays} format={(n) => `${n} ${n === 1 ? 'day' : 'days'}`} />
        <Stepper label="Travellers" value={people} min={1} max={20} onChange={setPeople} format={(n) => (n === 1 ? 'Just me' : `${n} people`)} />
      </div>

      <div>
        <label htmlFor="qf-budget" className={label}>Budget for the whole trip{people > 1 ? `, all ${people} of you` : ''}</label>
        <div className="relative">
          <span className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-[17px] text-ink-3">₹</span>
          <input id="qf-budget" inputMode="numeric" value={budget} onChange={(e) => setBudget(e.target.value.replace(/[^\d]/g, '').slice(0, 8))} placeholder="20000" className={`${field} pl-9 tabular-nums`} />
        </div>
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {BUDGETS.map((b) => <button key={b} type="button" onClick={() => setBudget(String(b))} className={chip(amount === b)}>{inr(b)}</button>)}
        </div>
        <p className="mt-2 text-sm text-ink-2" aria-live="polite">
          {validBudget
            ? <>About <span className="font-medium text-ink">{inr(perPersonDay)}</span> per person per day, stays included.{perPersonDay < 1200 ? ' Tight, but we’ll find good-value stays and street food.' : ''}</>
            : touched ? <span className="text-danger">Enter a budget of at least ₹1,000.</span> : 'Includes stays, food, sights and getting around.'}
        </p>
      </div>

      <div>
        <p className={label}><Sparkles className="mr-1.5 inline size-3.5 align-[-2px]" />What do you love?</p>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Interests">
          {INTERESTS.map((i) => {
            const on = prefs.includes(i);
            return (
              <button key={i} type="button" aria-pressed={on} onClick={() => setPrefs((p) => (on ? p.filter((x) => x !== i) : [...p, i].slice(-6)))} className={chip(on)}>{i}</button>
            );
          })}
        </div>
      </div>

      <div>
        <p className={label}><Leaf className="mr-1.5 inline size-3.5 align-[-2px]" />Food</p>
        <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Food">
          {([['veg', 'Vegetarian'], ['non_veg', 'Non-veg'], ['any', 'Anything']] as const).map(([v, l]) => (
            <button key={v} type="button" role="radio" aria-checked={diet === v} onClick={() => setDiet(v)} className={chip(diet === v)}>{l}</button>
          ))}
        </div>
      </div>

      <motion.button
        type="submit"
        disabled={busy}
        whileTap={{ scale: 0.98 }}
        className="flex h-14 w-full items-center justify-center gap-2 rounded-full bg-ink text-[17px] font-semibold text-bg transition-opacity disabled:opacity-50"
      >
        {busy ? 'Building…' : <>Build my trip <ArrowRight className="size-5" /></>}
      </motion.button>
      <p className="flex items-center justify-center gap-1.5 text-center text-[13px] text-ink-3"><Users className="size-3.5" />Real places, every day planned, ready in about 20 seconds.</p>
    </form>
  );
}
