'use client';

import { motion, useScroll, useTransform } from 'motion/react';
import { useRef } from 'react';
import { ButtonLink } from '../Button';
import { RevealWords } from '../Reveal';
import { ClipReel } from '../media/KenBurns';
import { GUIDE } from '@/lib/brand';
import { PlanButton } from '@/components/PlanButton';

const STATS = [
  { k: 'Morning to night', v: 'Every day, thoughtfully paced' },
  { k: 'Stays that fit', v: '3–4 lovely picks inside your budget' },
  { k: 'Yours to change', v: 'Swap, add or skip any stop' },
];

export function Hero() {
  const ref = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end start'] });
  const globeY = useTransform(scrollYProgress, [0, 1], ['0%', '18%']);
  const globeOpacity = useTransform(scrollYProgress, [0, 0.85], [1, 0]);
  const textY = useTransform(scrollYProgress, [0, 1], ['0%', '-25%']);

  return (
    <section ref={ref} className="grain relative isolate flex min-h-[100svh] overflow-hidden bg-night text-white">
      <motion.div style={{ y: globeY, opacity: globeOpacity }} className="absolute inset-0 -z-20">
        <motion.div initial={{ opacity: 0, scale: 1.08 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 2.4 }} className="absolute inset-0">
          <ClipReel captionClassName="top-28 right-6 sm:right-8 md:top-32" />
        </motion.div>
      </motion.div>
      {/* keeps the headline readable over bright scenes like Jaipur or Kerala */}
      <div className="pointer-events-none absolute inset-0 -z-10 bg-[linear-gradient(90deg,rgba(7,9,10,0.78)_0%,rgba(7,9,10,0.45)_45%,rgba(7,9,10,0.05)_75%),linear-gradient(0deg,rgba(7,9,10,0.85)_0%,transparent_45%)]" />

      <motion.div style={{ y: textY }} className="mx-auto flex w-full max-w-6xl flex-col justify-between px-6 pb-10 pt-36 sm:px-8 md:pt-44">
        <div className="max-w-2xl">
          <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.4, duration: 1 }} className="eyebrow mb-7 text-white/55">
            Meet {GUIDE}, your travel companion
          </motion.p>
          <h1 className="display text-[clamp(3.2rem,9vw,7.5rem)]">
            <RevealWords text="Travel, beautifully planned." accent={['beautifully']} delay={0.35} stagger={0.09} />
          </h1>
          <motion.p
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 1.1, duration: 1 }}
            className="mt-8 max-w-md text-[17px] leading-relaxed text-white/65"
          >
            Tell {GUIDE} where you’re dreaming of, what you’d like to spend and how many days you have. Get every morning, afternoon, evening and night planned — the famous sights, the food locals queue for, and a stay you’ll love.
          </motion.p>
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 1.3, duration: 1 }} className="mt-10 flex flex-wrap gap-3">
            <PlanButton variant="light" size="lg" arrow>Plan my trip</PlanButton>
            <ButtonLink href="/login" variant="outline-light" size="lg">Sign in</ButtonLink>
          </motion.div>
          <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 1.7, duration: 1 }} className="mt-4 text-[13px] text-white/50">
            Free · No card needed · Your plan in about 20 seconds
          </motion.p>
        </div>

        <motion.dl
          initial="hidden"
          animate="show"
          variants={{ show: { transition: { staggerChildren: 0.12, delayChildren: 1.6 } } }}
          className="mt-20 grid gap-px overflow-hidden rounded-2xl bg-white/10 ring-1 ring-white/10 sm:grid-cols-3"
        >
          {STATS.map((s) => (
            <motion.div
              key={s.k}
              variants={{ hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0 } }}
              className="bg-night/70 px-6 py-5 backdrop-blur-md"
            >
              <dt className="text-[15px] font-medium tracking-tight">{s.k}</dt>
              <dd className="mt-1 text-sm text-white/50">{s.v}</dd>
            </motion.div>
          ))}
        </motion.dl>
      </motion.div>

      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 2.4 }}
        className="pointer-events-none absolute bottom-6 left-1/2 hidden -translate-x-1/2 md:block"
        aria-hidden
      >
        <div className="flex h-9 w-5 justify-center rounded-full ring-1 ring-white/30">
          <motion.span animate={{ y: [6, 16, 6], opacity: [1, 0.2, 1] }} transition={{ repeat: Infinity, duration: 2, ease: 'easeInOut' }} className="mt-0 h-1.5 w-1 rounded-full bg-white/80" />
        </div>
      </motion.div>
    </section>
  );
}
