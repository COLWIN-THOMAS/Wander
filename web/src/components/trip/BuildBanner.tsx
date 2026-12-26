'use client';

import { useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Loader2, MapPinned, RotateCw } from 'lucide-react';
import { useState } from 'react';
import { api } from '@/lib/api';
import type { TripDetail } from '@/lib/types';

/** A long trip's route of bases, and how far the planning has got. Later bases fill in on their own. */
export function BuildBanner({ trip }: { trip: TripDetail }) {
  const qc = useQueryClient();
  const [retrying, setRetrying] = useState(false);
  const build = trip.build;
  if (!build || build.segments.length < 2) return null;
  // chunks of the same base shown as one stop on the route
  const bases: { key: number; base: string; days: number; from: number; to: number; status: 'ready' | 'planning' | 'failed' }[] = [];
  for (const seg of build.segments) {
    const last = bases[bases.length - 1];
    if (last && last.base === seg.base) {
      last.days += seg.days;
      last.to = seg.to_day;
      if (seg.status === 'failed' || (seg.status === 'planning' && last.status === 'ready')) last.status = seg.status;
    } else {
      bases.push({ key: seg.index, base: seg.base, days: seg.days, from: seg.from_day, to: seg.to_day, status: seg.status });
    }
  }
  const planning = bases.filter((s) => s.status === 'planning');
  const failed = bases.filter((s) => s.status === 'failed');
  async function retry() {
    setRetrying(true);
    try { await api(`/trips/${trip.id}/build/retry`, { method: 'POST' }); await qc.invalidateQueries({ queryKey: ['trip', trip.id] }); }
    finally { setRetrying(false); }
  }
  return (
    <div className="mb-5 rounded-[22px] bg-surface p-4 ring-1 ring-line sm:p-5">
      <p className="flex items-center gap-2 text-[13px] font-semibold uppercase tracking-[0.12em] text-ink-3"><MapPinned className="size-4" />Your route · {bases.length} bases</p>
      <ol className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-2 text-[14px]">
        {bases.map((s, i) => (
          <li key={s.key} className="flex items-center gap-2">
            {i > 0 && <span className="text-ink-3">→</span>}
            <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 ring-1 ${s.status === 'failed' ? 'text-danger ring-danger/40' : s.status === 'planning' ? 'text-ink-2 ring-line' : 'bg-ink text-bg ring-ink'}`}>
              {s.status === 'planning' && <Loader2 className="size-3.5 animate-spin" />}
              {s.status === 'failed' && <AlertTriangle className="size-3.5" />}
              {s.base} <span className="opacity-60">· {s.days}d</span>
            </span>
          </li>
        ))}
      </ol>
      {planning.length > 0 && (
        <p className="mt-3 text-sm text-ink-2">Planning {planning.map((s) => `${s.base} (days ${s.from}–${s.to})`).join(', ')} now - they’ll appear here in a minute or two. Explore the ready days meanwhile.</p>
      )}
      {failed.length > 0 && planning.length === 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p className="text-sm text-danger">Couldn’t plan {failed.map((s) => `${s.base} (days ${s.from}–${s.to})`).join(', ')}.</p>
          <button type="button" onClick={retry} disabled={retrying} className="inline-flex h-9 items-center gap-1.5 rounded-full bg-ink px-4 text-sm font-semibold text-bg disabled:opacity-50">
            {retrying ? <Loader2 className="size-4 animate-spin" /> : <RotateCw className="size-4" />}Try again
          </button>
        </div>
      )}
    </div>
  );
}
