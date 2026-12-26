'use client';

import { useQuery } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { MapPin, Sparkles } from 'lucide-react';
import { api } from '@/lib/api';
import { GUIDE } from '@/lib/brand';

type Progress = {
  stage: string;
  message?: string;
  highlights: string[];
  days: { day_number: number; city: string | null; places: string[] }[];
  done: boolean;
};

/** The trip coming together while Ava works: famous places first, then each day the moment it's written. */
const HINTS = [
  'Matching places to what you love…',
  'Keeping every day inside your budget…',
  'Saving the famous sights for the best time of day…',
  'Picking breakfast, lunch and dinner spots…',
  'Making sure no place shows up twice…',
];

function useRotating(lines: string[], ms = 3200) {
  const [i, setI] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setI((n) => (n + 1) % lines.length), ms);
    return () => clearInterval(t);
  }, [lines, ms]);
  return lines[i];
}

export function LiveBuild({ sessionId, daysCount }: { sessionId: string; daysCount?: number | null }) {
  const ref = useRef<HTMLDivElement>(null);
  const hint = useRotating(HINTS);
  const q = useQuery({
    queryKey: ['build-progress', sessionId],
    queryFn: () => api<Progress>(`/chat/${sessionId}/progress`, { timeoutMs: 8000 }),
    refetchInterval: 1200,
    refetchIntervalInBackground: true,
    retry: false,
  });
  const p = q.data;
  const days = p?.days ?? [];
  const total = Math.max(daysCount ?? 0, days.length);
  const waiting = Math.max(total - days.length, 0);
  const pct = total ? Math.round((days.length / total) * 100) : 0;
  const message = p && p.stage !== 'idle' && p.message ? p.message : 'Getting started…';
  const thinking = days.length === 0 && (p?.stage === 'writing' || p?.stage === 'refining');
  const seen = `${days.length}:${p?.highlights?.length ?? 0}`;
  // keep the newest day in view as the card grows
  useEffect(() => { ref.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [seen]);

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      ref={ref}
      className="ml-10 scroll-mb-4 overflow-hidden rounded-[24px] bg-night text-white"
      aria-live="polite"
      aria-busy="true"
    >
      <div className="px-6 pb-5 pt-6">
        <p className="flex items-center gap-2 text-[13px] uppercase tracking-[0.14em] text-sand">
          <span className="relative flex size-2">
            <span className="absolute inset-0 animate-ping rounded-full bg-sand opacity-70" />
            <span className="relative size-2 rounded-full bg-sand" />
          </span>
          {GUIDE} is building your trip
        </p>
        <AnimatePresence mode="wait">
          <motion.p key={message} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} className="mt-3 text-[19px] font-medium tracking-tight">
            {message}
          </motion.p>
        </AnimatePresence>
        {thinking && (
          <AnimatePresence mode="wait">
            <motion.p key={hint} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.4 }} className="mt-1 text-[14px] text-white/50">
              {hint}
            </motion.p>
          </AnimatePresence>
        )}
        {total > 0 && (
          <div className="mt-4 h-1 overflow-hidden rounded-full bg-white/10" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Days written">
            <motion.div className="h-full rounded-full bg-sand" animate={{ width: `${Math.max(pct, 4)}%` }} transition={{ type: 'spring', stiffness: 120, damping: 24 }} />
          </div>
        )}
      </div>

      {p?.highlights?.length ? (
        <div className="flex flex-wrap items-center gap-1.5 px-6 pb-5">
          <Sparkles className="size-3.5 text-sand" />
          <span className="text-[13px] text-white/50">Not to miss:</span>
          {p.highlights.slice(0, 4).map((h, i) => (
            <motion.span key={h} initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: i * 0.12 }} className="rounded-full bg-white/10 px-2.5 py-1 text-[13px] text-white/85">
              {h}
            </motion.span>
          ))}
        </div>
      ) : null}

      <ol className="space-y-px border-t border-white/10">
        <AnimatePresence initial={false}>
          {days.map((d) => (
            <motion.li
              key={d.day_number}
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
              className="overflow-hidden bg-white/[0.03]"
            >
              <div className="flex gap-4 px-6 py-3.5">
                <span className="w-12 shrink-0 text-[13px] font-semibold text-sand">Day {d.day_number}</span>
                <div className="min-w-0">
                  {d.city && <p className="flex items-center gap-1 text-[12px] text-white/45"><MapPin className="size-3" />{d.city}</p>}
                  <p className="text-[14px] leading-snug text-white/85">{d.places.join(' · ') || 'A slower day'}</p>
                </div>
              </div>
            </motion.li>
          ))}
        </AnimatePresence>
        {Array.from({ length: Math.min(waiting, 5) }).map((_, i) => (
          <li key={`w${i}`} className="flex items-center gap-4 px-6 py-3.5">
            <span className="w-12 shrink-0 text-[13px] text-white/30">Day {days.length + i + 1}</span>
            <span className="h-3 flex-1 animate-pulse rounded-full bg-white/[0.07]" style={{ maxWidth: `${70 - i * 8}%` }} />
          </li>
        ))}
      </ol>
    </motion.div>
  );
}
