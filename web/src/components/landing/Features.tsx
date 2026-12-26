'use client';

import { motion } from 'motion/react';
import { BedDouble, Check, Leaf, MapPin, Drumstick, Wallet } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { api, photoUrl } from '@/lib/api';
import { inr } from '@/lib/format';
import type { SampleTrip } from '@/lib/types';
import { FadeUp, RevealWords } from '../Reveal';

const EASE = [0.16, 1, 0.3, 1] as const;

/** Real stays from the sample plans: a photo only where Google has one, prices exactly as the plan has them. */
function StaysCard() {
  const q = useQuery({
    queryKey: ['samples'],
    queryFn: () => api<{ samples: SampleTrip[] }>('/public/samples', { auth: false, timeoutMs: 8000 }),
    staleTime: 600_000,
    retry: 0,
  });
  const stays = (q.data?.samples ?? []).flatMap((s) => s.stays ?? []).slice(0, 3);
  const [picked, setPicked] = useState(0);
  return (
    <div className="flex h-full flex-col">
      <header className="flex items-start justify-between gap-6">
        <div>
          <BedDouble className="size-5 text-accent" strokeWidth={1.75} />
          <h3 className="mt-5 text-[26px] font-semibold leading-tight tracking-[-0.035em]">Stays that respect your budget.</h3>
          <p className="mt-3 max-w-sm text-ink-2">Three or four lovely places in your price range, with real photos and honest reviews. Tap one and it’s in your plan — one hotel for the whole trip, unless your route needs a move.</p>
        </div>
      </header>
      {stays.length > 0 && (
        <>
          <p className="mt-6 text-[13px] text-ink-3">From our sample plans</p>
          <div className={`mt-3 grid flex-1 items-start gap-3 ${stays.length > 1 ? 'sm:grid-cols-2' : ''} ${stays.length > 2 ? 'lg:grid-cols-3' : ''}`}>
            {stays.map((s, i) => (
              <button
                key={s.name}
                type="button"
                onClick={() => setPicked(i)}
                aria-pressed={picked === i}
                className={`group relative overflow-hidden rounded-2xl text-left ring-1 transition-[box-shadow,transform] duration-500 ease-out-expo hover:-translate-y-1 ${
                  picked === i ? 'ring-2 ring-accent' : 'ring-line'
                }`}
              >
                {s.photo && (
                  <div className="relative aspect-[4/3] overflow-hidden bg-surface-2">
                    {/* eslint-disable-next-line @next/next/no-img-element -- signed link to the stay's Google photo */}
                    <img src={photoUrl(s.photo)} alt="" loading="lazy" className="size-full object-cover transition-transform duration-700 ease-out-expo group-hover:scale-105" />
                    {s.photo_author && <span className="absolute bottom-1.5 left-2 rounded bg-black/40 px-1.5 py-0.5 text-[10px] text-white/85">{s.photo_author}</span>}
                  </div>
                )}
                <div className="bg-surface p-4">
                  <p className="truncate pr-8 font-medium tracking-tight">{s.name}</p>
                  <p className="mt-1 flex items-center gap-1 text-sm text-ink-3"><MapPin className="size-3.5" />{s.city}</p>
                  <p className="mt-3 text-sm"><span className="font-semibold tabular-nums text-ink">{inr(s.nightly)}</span><span className="text-ink-3"> / night in the plan</span></p>
                </div>
                <motion.span
                  initial={false}
                  animate={{ scale: picked === i ? 1 : 0, opacity: picked === i ? 1 : 0 }}
                  transition={{ type: 'spring', stiffness: 500, damping: 28 }}
                  className="absolute right-3 top-3 grid size-7 place-items-center rounded-full bg-accent text-accent-ink shadow-lg"
                >
                  <Check className="size-4" strokeWidth={2.5} />
                </motion.span>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function FoodCard() {
  const [veg, setVeg] = useState(true);
  const dishes = veg
    ? ['Dal baati churma', 'Pyaaz kachori', 'Ghewar']
    : ['Laal maas', 'Safed maas', 'Jungli maas'];
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between">
        {veg ? <Leaf className="size-5 text-accent" strokeWidth={1.75} /> : <Drumstick className="size-5 text-[#b4532a]" strokeWidth={1.75} />}
        <div role="radiogroup" aria-label="Diet" className="relative flex rounded-full bg-surface-2 p-1 text-sm font-medium">
          {(['Veg', 'Non-veg'] as const).map((label) => {
            const on = (label === 'Veg') === veg;
            return (
              <button key={label} role="radio" aria-checked={on} type="button" onClick={() => setVeg(label === 'Veg')} className="relative z-10 rounded-full px-3.5 py-1.5">
                {on && <motion.span layoutId="diet-pill" className="absolute inset-0 -z-10 rounded-full bg-surface shadow-sm" transition={{ type: 'spring', stiffness: 500, damping: 35 }} />}
                <span className={on ? 'text-ink' : 'text-ink-3'}>{label}</span>
              </button>
            );
          })}
        </div>
      </div>
      <h3 className="mt-5 text-[26px] font-semibold leading-tight tracking-[-0.035em]">Eat like a local.</h3>
      <p className="mt-3 text-ink-2">Places that match how you eat, and the dish each one is famous for.</p>
      <ul className="mt-6 space-y-2">
        {dishes.map((d, i) => (
          <motion.li
            key={d}
            initial={{ opacity: 0, x: -8 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: i * 0.06, duration: 0.5, ease: EASE }}
            className="flex items-center justify-between rounded-xl bg-surface-2 px-4 py-3 text-[15px]"
          >
            {d}
            <span className="eyebrow text-ink-3">Must try</span>
          </motion.li>
        ))}
      </ul>
    </div>
  );
}

function BudgetCard() {
  return (
    <div className="flex h-full flex-col">
      <Wallet className="size-5 text-accent" strokeWidth={1.75} />
      <h3 className="mt-5 text-[26px] font-semibold leading-tight tracking-[-0.035em]">Spend, right where you plan.</h3>
      <p className="mt-3 text-ink-2">Note what you paid, right on each stop. See at a glance how you’re doing — no spreadsheets, no typing twice.</p>
      <div className="mt-auto pt-8">
        <div className="flex items-end justify-between">
          <div>
            <p className="text-sm text-ink-3">Spent so far</p>
            <p className="text-3xl font-semibold tracking-[-0.04em] tabular-nums">₹11,250</p>
          </div>
          <p className="text-right text-sm text-ink-3">Planned by now<br /><span className="font-medium text-ink tabular-nums">₹12,400</span></p>
        </div>
        <div className="relative mt-4 h-2.5 overflow-hidden rounded-full bg-surface-2">
          <motion.div initial={{ width: 0 }} whileInView={{ width: '61%' }} viewport={{ once: true }} transition={{ duration: 1.6, ease: EASE, delay: 0.2 }} className="absolute inset-y-0 left-0 rounded-full bg-accent" />
          <motion.div initial={{ left: 0, opacity: 0 }} whileInView={{ left: '67%', opacity: 1 }} viewport={{ once: true }} transition={{ duration: 1.6, ease: EASE, delay: 0.2 }} className="absolute inset-y-0 w-0.5 bg-ink" />
        </div>
        <p className="mt-3 text-sm text-accent">₹1,150 under plan — nicely done.</p>
      </div>
    </div>
  );
}

function NearMeCard() {
  return (
    <div className="relative flex h-full flex-col overflow-hidden">
      <div className="pointer-events-none absolute -right-10 -top-10 grid size-56 place-items-center" aria-hidden>
        {[0, 1, 2].map((i) => (
          <motion.span
            key={i}
            className="absolute size-full rounded-full ring-1 ring-white/30"
            animate={{ scale: [0.2, 1], opacity: [0.8, 0] }}
            transition={{ repeat: Infinity, duration: 3, delay: i, ease: 'easeOut' }}
          />
        ))}
        <span className="size-3 rounded-full bg-sand shadow-[0_0_20px_4px_rgba(201,164,106,0.6)]" />
      </div>
      <MapPin className="size-5 text-sand" strokeWidth={1.75} />
      <h3 className="mt-5 max-w-[14ch] text-[26px] font-semibold leading-tight tracking-[-0.035em]">“Where&apos;s good food near me?”</h3>
      <p className="mt-3 max-w-xs text-white/60">Just ask. Breakfast, lunch, a chai stop or dinner — the best-loved spots around you, right now.</p>
    </div>
  );
}

export function Features() {
  return (
    <section className="bg-bg px-6 pb-28 sm:px-8 md:pb-40">
      <div className="mx-auto max-w-6xl">
        <div className="max-w-2xl">
          <p className="eyebrow text-accent">Everything in one place</p>
          <h2 className="display mt-5 text-[clamp(2.4rem,5vw,4.2rem)]">
            <RevealWords inView text="Thoughtful, down to the last rupee." accent={['last', 'rupee.']} stagger={0.05} />
          </h2>
        </div>
        <div className="mt-14 grid gap-4 md:grid-cols-6">
          <FadeUp className="rounded-[28px] bg-surface p-7 ring-1 ring-line sm:p-9 md:col-span-4"><StaysCard /></FadeUp>
          <FadeUp delay={0.08} className="rounded-[28px] bg-surface p-7 ring-1 ring-line sm:p-9 md:col-span-2"><FoodCard /></FadeUp>
          <FadeUp delay={0.04} className="rounded-[28px] bg-surface p-7 ring-1 ring-line sm:p-9 md:col-span-3"><BudgetCard /></FadeUp>
          <FadeUp delay={0.12} className="rounded-[28px] bg-night p-7 text-white sm:p-9 md:col-span-3"><NearMeCard /></FadeUp>
        </div>
      </div>
    </section>
  );
}
