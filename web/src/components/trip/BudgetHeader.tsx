'use client';

import { motion } from 'motion/react';
import { plannedByNow } from '@/lib/dayparts';
import { inr } from '@/lib/format';
import type { TripDetail } from '@/lib/types';

const EASE = [0.16, 1, 0.3, 1] as const;

export function BudgetHeader({ trip }: { trip: TripDetail }) {
  const planned = trip.days.reduce((s, d) => s + d.estimated_total, 0);
  // everything logged - including spends not tied to one stop (a taxi, a shared bill)
  const spent = trip.spend_total ?? trip.days.reduce((s, d) => s + d.spend_so_far, 0);
  const byNow = plannedByNow(trip);
  const budget = trip.budget_total;
  const max = Math.max(budget, spent, 1);
  const delta = byNow - spent;
  const started = byNow > 0 || spent > 0;

  const stats = [
    { k: 'Budget', v: inr(budget) },
    trip.build?.status === 'building'
      ? { k: 'Planned so far', v: inr(planned), sub: 'more days on the way' } // a long trip's later bases are still being planned
      : { k: 'Plan total', v: inr(planned), sub: `${inr(Math.max(budget - planned, 0))} spare` },
    { k: 'Should have spent by now', v: inr(byNow) },
    { k: 'Actually spent', v: inr(spent), accent: true },
  ];

  return (
    <div className="glass rounded-[28px] p-6 ring-1 ring-line shadow-[0_30px_80px_-40px_rgba(0,0,0,0.35)] sm:p-8">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-5 md:grid-cols-4">
        {stats.map((s) => (
          <div key={s.k}>
            <dt className="text-[13px] text-ink-3">{s.k}</dt>
            <dd className={`mt-1 text-[26px] font-semibold tracking-[-0.04em] tabular-nums ${s.accent ? 'text-accent' : ''}`}>{s.v}</dd>
            {s.sub && <dd className="text-xs text-ink-3 tabular-nums">{s.sub}</dd>}
          </div>
        ))}
      </dl>
      <div className="relative mt-6 h-3 overflow-hidden rounded-full bg-surface-2" role="img" aria-label={`Spent ${inr(spent)} of ${inr(budget)}; plan says ${inr(byNow)} by now`}>
        <motion.div className="absolute inset-y-0 left-0 rounded-full bg-ink/10" initial={{ width: 0 }} animate={{ width: `${(planned / max) * 100}%` }} transition={{ duration: 1.2, ease: EASE }} />
        <motion.div className={`absolute inset-y-0 left-0 rounded-full ${spent > byNow && started ? 'bg-[#c4622d]' : 'bg-accent'}`} initial={{ width: 0 }} animate={{ width: `${(spent / max) * 100}%` }} transition={{ duration: 1.2, ease: EASE, delay: 0.15 }} />
        <motion.div className="absolute inset-y-[-3px] w-[3px] rounded-full bg-ink" initial={{ left: 0 }} animate={{ left: `${(byNow / max) * 100}%` }} transition={{ duration: 1.2, ease: EASE, delay: 0.3 }} />
      </div>
      <p className="mt-3 text-sm text-ink-2">
        {!started
          ? 'Tick places off and add what you pay as you go — the bar tracks you against the plan.'
          : Math.abs(delta) < 1
            ? <><span className="font-medium text-accent">Right on plan</span> so far.</>
          : delta > 0
            ? <><span className="font-medium text-accent">{inr(delta)} under plan</span> so far. Nicely done.</>
            : <><span className="font-medium text-[#c4622d]">{inr(-delta)} over plan</span> so far — Ava can rebalance the days ahead.</>}
      </p>
    </div>
  );
}
