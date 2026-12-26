'use client';

import { ChevronDown, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import type { TripDetail } from '@/lib/types';

/** "We checked your plan": every stop that was moved or replaced before you saw it - for opening hours,
 * repeats or budget - and why. Builds trust that the plan works on the ground. */
export function PlanChecks({ trip }: { trip: TripDetail }) {
  const [open, setOpen] = useState(false);
  const checks = trip.plan_checks ?? [];
  if (!checks.length) return null;
  return (
    <div className="mt-4 rounded-2xl bg-accent-soft/60 ring-1 ring-accent/20">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="flex w-full items-center gap-3 px-4 py-3 text-left">
        <ShieldCheck className="size-5 shrink-0 text-accent" />
        <span className="flex-1 text-[15px]"><span className="font-semibold">Checked before you saw it</span> - {checks.length} {checks.length === 1 ? 'fix' : 'fixes'} for opening times, repeats and budget</span>
        <ChevronDown className={`size-4 shrink-0 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <ul className="space-y-2 px-4 pb-4">
          {checks.map((c, i) => (
            <li key={i} className="rounded-xl bg-bg/70 px-3.5 py-2.5 text-[14px]">
              <p className="font-medium">{c.day ? `Day ${c.day} · ` : ''}{c.place}</p>
              <p className="text-ink-2">{c.problem}. <span className="text-ink">{c.fix}.</span></p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
