'use client';

import { AnimatePresence, motion } from 'motion/react';
import { CalendarDays, Check, Compass, Heart, IndianRupee, Timer, Users, Utensils } from 'lucide-react';
import dynamic from 'next/dynamic';
import { useEffect, useState } from 'react';
import { DestinationBackdrop } from '../media/KenBurns';
import type { Mood } from '../robot/Robot';
import { inr } from '@/lib/format';
import type { Slots } from '@/lib/types';

const Robot = dynamic(() => import('../robot/Robot'), { ssr: false });

const BUILD_LINES = [
  'Looking up real places in your destination…',
  'Finding stays that keep you on budget…',
  'Picking breakfast, lunch and dinner spots…',
  'Spreading the best sights across every day…',
  'Ordering stops so you don’t zig-zag…',
  'Checking it all adds up…',
];

function slotChips(s: Slots) {
  const dates = s.start_date && s.start_date !== 'undecided'
    ? new Date(s.start_date + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
    : s.start_date === 'undecided' ? 'Flexible' : null;
  return [
    { k: 'Where', v: s.destination ?? null, icon: Compass },
    { k: 'Budget', v: s.budget_total ? inr(s.budget_total) : null, icon: IndianRupee },
    { k: 'Days', v: s.days_count ? `${s.days_count}` : null, icon: Timer },
    { k: 'Who', v: s.travellers ? (s.travellers === 1 ? 'Just you' : `${s.travellers} people`) : null, icon: Users },
    { k: 'When', v: dates, icon: CalendarDays },
    { k: 'Loves', v: s.preferences?.length ? s.preferences.slice(0, 2).join(', ') : null, icon: Heart },
    { k: 'Food', v: s.diet ? { veg: 'Veg', non_veg: 'Non-veg', any: 'Anything' }[s.diet] : null, icon: Utensils },
  ];
}

function BuildingTicker() {
  const [i, setI] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setI((n) => (n + 1) % BUILD_LINES.length), 3200);
    return () => clearInterval(t);
  }, []);
  return (
    <AnimatePresence mode="wait">
      <motion.p key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.5 }} className="text-white/75">
        {BUILD_LINES[i]}
      </motion.p>
    </AnimatePresence>
  );
}

export function Stage({ mood, energy, waveKey, caption, slots, building, children }: {
  mood: Mood;
  energy: React.RefObject<number>;
  waveKey: number;
  caption: string | null;
  slots: Slots;
  building: boolean;
  children?: React.ReactNode;
}) {
  const chips = slotChips(slots);
  return (
    <section className="relative isolate flex min-h-[46svh] flex-col overflow-hidden bg-night text-white lg:min-h-0">
      <div className="absolute inset-0 -z-20 opacity-60">
        <DestinationBackdrop destination={slots.destination} />
      </div>
      <div className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(60%_55%_at_50%_45%,rgba(7,9,10,0.25),rgba(7,9,10,0.82)_75%)]" />

      {children}

      <div className="relative flex-1">
        <motion.div
          className="absolute inset-0"
          initial={{ opacity: 0, y: 40, scale: 0.9 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 1.4, ease: [0.16, 1, 0.3, 1] }}
        >
          <Robot mood={mood} energy={energy} waveKey={waveKey} />
        </motion.div>
      </div>

      <div className="relative z-10 mx-auto w-full max-w-xl px-6 pb-5 text-center">
        <div className="min-h-[3.5rem]">
          {building ? (
            <div>
              <p className="text-lg font-medium tracking-tight">Building your trip</p>
              <BuildingTicker />
            </div>
          ) : (
            <AnimatePresence mode="wait">
              {caption && (
                <motion.p
                  key={caption}
                  initial={{ opacity: 0, y: 10, filter: 'blur(6px)' }}
                  animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.6 }}
                  className="line-clamp-3 text-[17px] leading-snug text-white/90 [text-shadow:0_2px_20px_rgba(0,0,0,0.5)] sm:text-lg"
                >
                  {caption}
                </motion.p>
              )}
            </AnimatePresence>
          )}
        </div>
      </div>

      <ul className="relative z-10 mx-auto mb-5 hidden max-w-2xl flex-wrap justify-center gap-2 px-6 sm:flex">
        {chips.map((c) => (
          <motion.li
            key={c.k}
            layout
            className={`flex h-9 items-center gap-2 rounded-full px-3.5 text-[13px] backdrop-blur-md transition-colors duration-500 ${
              c.v ? 'bg-white/15 text-white ring-1 ring-white/25' : 'bg-white/[0.04] text-white/40 ring-1 ring-white/10'
            }`}
          >
            {c.v ? <Check className="size-3.5 text-[#9ff3d4]" strokeWidth={2.5} /> : <c.icon className="size-3.5" />}
            <span className="font-medium">{c.k}</span>
            {c.v && <span className="max-w-[9rem] truncate text-white/70">{c.v}</span>}
          </motion.li>
        ))}
      </ul>
    </section>
  );
}
