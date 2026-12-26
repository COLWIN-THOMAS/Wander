'use client';

import { AnimatePresence, motion } from 'motion/react';
import { Church, Landmark, Plus, RefreshCw, Shuffle, UtensilsCrossed, Waves, X } from 'lucide-react';
import { useState } from 'react';
import { FadeUp, RevealWords } from '../Reveal';
import { GUIDE } from '@/lib/brand';

type Stop = { id: string; icon: React.ElementType; part: string; options: { name: string; note: string }[] };

const START: Stop[] = [
  { id: 'a', icon: Waves, part: 'Morning', options: [
    { name: 'Baga Beach', note: 'Lively, best before 10am' },
    { name: 'Butterfly Beach', note: 'A short boat ride, almost empty' },
    { name: 'Cola Beach', note: 'A lagoon meets the sea' },
  ] },
  { id: 'b', icon: UtensilsCrossed, part: 'Afternoon', options: [
    { name: 'Ritz Classic', note: 'Order the fish thali' },
    { name: 'Vinayak Family Restaurant', note: 'Prawn curry rice, local favourite' },
    { name: 'Mum’s Kitchen', note: 'Old Goan recipes' },
  ] },
  { id: 'c', icon: Landmark, part: 'Evening', options: [
    { name: 'Fort Aguada', note: 'Sunset over the Mandovi' },
    { name: 'Chapora Fort', note: 'The view everyone photographs' },
    { name: 'Reis Magos Fort', note: 'Quiet, golden-hour walls' },
  ] },
];

const ADD = { id: 'd', icon: Church, part: 'Morning', options: [{ name: 'Basilica of Bom Jesus', note: 'Shoulders covered · open from 9am' }] };

function Row({ stop, pick, onSwap, onSkip }: { stop: Stop; pick: number; onSwap: () => void; onSkip: () => void }) {
  const o = stop.options[pick % stop.options.length];
  return (
    <motion.li
      layout
      initial={{ opacity: 0, y: 12, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, x: 40, transition: { duration: 0.3 } }}
      transition={{ type: 'spring', stiffness: 380, damping: 32 }}
      className="flex items-center gap-4 rounded-2xl bg-white/[0.06] px-4 py-3.5 ring-1 ring-inset ring-white/10"
    >
      <stop.icon className="size-[18px] shrink-0 text-sand" strokeWidth={1.75} />
      <div className="min-w-0 flex-1">
        <p className="text-[11px] uppercase tracking-[0.14em] text-white/40">{stop.part}</p>
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={o.name}
            initial={{ opacity: 0, y: 8, filter: 'blur(6px)' }}
            animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
            exit={{ opacity: 0, y: -8, filter: 'blur(6px)' }}
            transition={{ duration: 0.35 }}
          >
            <p className="truncate font-medium tracking-tight text-white">{o.name}</p>
            <p className="truncate text-sm text-white/50">{o.note}</p>
          </motion.div>
        </AnimatePresence>
      </div>
      {stop.options.length > 1 && (
        <button type="button" onClick={onSwap} className="inline-flex h-9 items-center gap-1.5 rounded-full bg-white/10 px-3.5 text-[13px] font-medium text-white transition-colors hover:bg-white/20">
          <Shuffle className="size-3.5" /> Swap
        </button>
      )}
      <button type="button" onClick={onSkip} aria-label={`Skip ${o.name}`} className="grid size-9 place-items-center rounded-full text-white/45 transition-colors hover:bg-white/10 hover:text-white">
        <X className="size-4" />
      </button>
    </motion.li>
  );
}

/** A small, real-feeling demo: every stop can be swapped, skipped or added to, and nothing repeats. */
export function YoursToChange() {
  const [stops, setStops] = useState<Stop[]>(START);
  const [picks, setPicks] = useState<Record<string, number>>({});
  const added = stops.some((s) => s.id === ADD.id);

  return (
    <section className="bg-bg px-4 pb-28 sm:px-6 md:pb-40">
      <div className="grain relative isolate mx-auto grid max-w-6xl gap-12 overflow-hidden rounded-[36px] bg-night px-7 py-14 text-white sm:px-12 md:grid-cols-[1fr_1.05fr] md:gap-16 md:py-20">
        <div className="pointer-events-none absolute -left-24 -top-24 -z-10 size-[420px] rounded-full bg-[radial-gradient(circle,rgba(31,77,60,0.75),transparent_65%)]" />
        <div className="self-center">
          <p className="eyebrow text-sand">Yours to change</p>
          <h2 className="display mt-5 text-[clamp(2.4rem,5vw,4rem)]">
            <RevealWords inView text="Love it? Keep it. Don’t? Swap it." accent={['Swap', 'it.']} stagger={0.05} />
          </h2>
          <FadeUp delay={0.15}>
            <p className="mt-6 max-w-md text-[17px] leading-relaxed text-white/60">
              Every stop is yours to swap, skip or add to — in a tap, or by just asking {GUIDE}. Want a famous temple, a quieter beach or a cheaper lunch? Done. And you’ll never see the same place twice.
            </p>
          </FadeUp>
        </div>

        <FadeUp delay={0.1}>
          <div className="rounded-[28px] bg-white/[0.04] p-4 ring-1 ring-white/10 backdrop-blur-sm sm:p-5">
            <div className="flex items-center justify-between px-2 pb-4 pt-1">
              <p className="font-semibold tracking-tight">Day 2 · North Goa</p>
              <button type="button" onClick={() => { setStops(START); setPicks({}); }} className="inline-flex items-center gap-1.5 text-[13px] text-white/45 transition-colors hover:text-white">
                <RefreshCw className="size-3.5" /> Reset
              </button>
            </div>
            <ul className="space-y-2.5">
              <AnimatePresence initial={false}>
                {stops.map((s) => (
                  <Row
                    key={s.id}
                    stop={s}
                    pick={picks[s.id] ?? 0}
                    onSwap={() => setPicks((p) => ({ ...p, [s.id]: (p[s.id] ?? 0) + 1 }))}
                    onSkip={() => setStops((list) => list.filter((x) => x.id !== s.id))}
                  />
                ))}
              </AnimatePresence>
            </ul>
            {stops.length === 0 && <p className="px-2 py-6 text-center text-sm text-white/45">A free day. Sometimes that’s the best plan.</p>}
            <div className="mt-4 flex flex-wrap gap-2 px-1">
              <button
                type="button"
                disabled={added}
                onClick={() => setStops((list) => [ADD, ...list])}
                className="inline-flex h-9 items-center gap-1.5 rounded-full bg-sand px-3.5 text-[13px] font-medium text-[#1a1408] transition-opacity disabled:opacity-40"
              >
                <Plus className="size-3.5" /> A famous church
              </button>
              <span className="inline-flex h-9 items-center rounded-full px-3 text-[13px] text-white/45 ring-1 ring-inset ring-white/15">“Make the evening slower”</span>
            </div>
          </div>
        </FadeUp>
      </div>
    </section>
  );
}
