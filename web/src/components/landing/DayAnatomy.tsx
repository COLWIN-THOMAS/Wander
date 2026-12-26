'use client';

import { motion, useScroll, useTransform } from 'motion/react';
import { Coffee, Landmark, Moon, Sunset, UtensilsCrossed, ShoppingBag, Sparkles, Mountain } from 'lucide-react';
import { useRef } from 'react';
import { FadeUp, RevealWords } from '../Reveal';

type Slot = {
  part: string;
  hours: string;
  gradient: string;
  dark: boolean;
  items: { icon: React.ElementType; name: string; note: string; cost: string }[];
};

const SAMPLE: Slot[] = [
  {
    part: 'Morning', hours: '7 – 11 am', dark: false,
    gradient: 'linear-gradient(155deg,#fbe6c8 0%,#f4c39a 55%,#eaa27f 100%)',
    items: [
      { icon: Coffee, name: 'Tapri Central', note: 'Masala chai & poha, rooftop view', cost: '₹320' },
      { icon: Landmark, name: 'Amber Fort', note: 'Arrive before the crowds', cost: '₹200' },
    ],
  },
  {
    part: 'Afternoon', hours: '12 – 4 pm', dark: false,
    gradient: 'linear-gradient(155deg,#dcefe9 0%,#a9d3cb 50%,#76b0a8 100%)',
    items: [
      { icon: UtensilsCrossed, name: 'Laxmi Misthan Bhandar', note: 'Veg thali & ghewar', cost: '₹450' },
      { icon: Landmark, name: 'City Palace', note: 'Then Jantar Mantar, 4 min walk', cost: '₹700' },
    ],
  },
  {
    part: 'Evening', hours: '5 – 8 pm', dark: true,
    gradient: 'linear-gradient(155deg,#f1a77f 0%,#b5607a 55%,#5b3a6e 100%)',
    items: [
      { icon: Mountain, name: 'Nahargarh Fort', note: 'Sunset over the pink city', cost: '₹200' },
      { icon: ShoppingBag, name: 'Johari Bazaar', note: 'Block prints & silver', cost: 'You decide' },
    ],
  },
  {
    part: 'Night', hours: '8 pm onward', dark: true,
    gradient: 'linear-gradient(155deg,#26305a 0%,#141a35 55%,#080b18 100%)',
    items: [
      { icon: Sparkles, name: 'Chokhi Dhani', note: 'Rajasthani dinner & folk music', cost: '₹1,100' },
      { icon: Moon, name: 'Back to your stay', note: 'Same hotel all trip — no repacking', cost: '' },
    ],
  },
];

const ICONS = { Morning: Coffee, Afternoon: UtensilsCrossed, Evening: Sunset, Night: Moon } as const;

function SlotCard({ slot, index }: { slot: Slot; index: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'center center'] });
  const scale = useTransform(scrollYProgress, [0, 1], [0.92, 1]);
  const rotate = useTransform(scrollYProgress, [0, 1], [index % 2 ? 2.5 : -2.5, 0]);
  const Icon = ICONS[slot.part as keyof typeof ICONS];
  const text = slot.dark ? 'text-white' : 'text-[#14130f]';
  const sub = slot.dark ? 'text-white/65' : 'text-[#14130f]/60';
  return (
    <motion.article
      ref={ref}
      style={{ scale, rotate, background: slot.gradient }}
      className={`relative overflow-hidden rounded-[28px] p-7 shadow-[0_30px_80px_-40px_rgba(0,0,0,0.45)] sm:p-9 ${text}`}
    >
      <div className="pointer-events-none absolute -right-16 -top-16 size-56 rounded-full bg-white/20 blur-3xl" />
      <header className="relative flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className={`grid size-10 place-items-center rounded-full ${slot.dark ? 'bg-white/15' : 'bg-white/55'}`}>
            <Icon className="size-[18px]" strokeWidth={1.75} />
          </span>
          <div>
            <h3 className="text-2xl font-semibold tracking-[-0.03em]">{slot.part}</h3>
            <p className={`text-sm ${sub}`}>{slot.hours}</p>
          </div>
        </div>
        <span className={`eyebrow ${sub}`}>Day 1</span>
      </header>
      <ul className="relative mt-8 space-y-3">
        {slot.items.map((it) => (
          <li key={it.name} className={`flex items-center gap-4 rounded-2xl px-4 py-3.5 ${slot.dark ? 'bg-white/10' : 'bg-white/45'} backdrop-blur-sm`}>
            <it.icon className="size-[18px] shrink-0 opacity-80" strokeWidth={1.75} />
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium tracking-tight">{it.name}</p>
              <p className={`truncate text-sm ${sub}`}>{it.note}</p>
            </div>
            {it.cost && <span className="shrink-0 text-sm font-medium tabular-nums">{it.cost}</span>}
          </li>
        ))}
      </ul>
    </motion.article>
  );
}

export function DayAnatomy() {
  return (
    <section className="relative bg-bg px-6 py-28 sm:px-8 md:py-40">
      <div className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-14 md:grid-cols-[0.9fr_1.1fr] md:gap-20">
        <div className="md:sticky md:top-32 md:self-start">
          <p className="eyebrow text-accent">A day, the way you&apos;d live it</p>
          <h2 className="display mt-5 text-[clamp(2.6rem,5.5vw,4.6rem)]">
            <RevealWords inView text="From first chai to the last star." accent={['last', 'star.']} stagger={0.05} />
          </h2>
          <FadeUp delay={0.2}>
            <p className="mt-7 max-w-sm text-[17px] leading-relaxed text-ink-2">
              Sights before the crowds. Long, lazy lunches. Sunset from exactly the right spot. The famous forts, temples and churches are all there, nearby stops sit side by side, and you never get the same place twice.
            </p>
          </FadeUp>
        </div>
        <div className="space-y-6">
          {SAMPLE.map((s, i) => <SlotCard key={s.part} slot={s} index={i} />)}
        </div>
      </div>
    </section>
  );
}
