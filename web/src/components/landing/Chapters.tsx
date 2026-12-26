'use client';

import { motion, useScroll, useTransform, type MotionValue } from 'motion/react';
import { useRef } from 'react';
import { CLIPS, useCanPlayVideo } from '@/lib/clips';
import { GUIDE } from '@/lib/brand';
import { PlanButton } from '@/components/PlanButton';

/* A story told by scrolling, the way product films are cut: the screen holds still, the footage
 * changes behind three short lines, and each line answers the one question a visitor has at that
 * moment - "what do I do?", "what do I get?", "then what?". */
const CHAPTERS = [
  { clip: 'ladakh', eyebrow: `Meet ${GUIDE}`, title: 'Tell Ava where your heart is set.', body: 'Your budget, your dates, how you eat. Say it the way you’d tell a friend, or tap through a short form.' },
  { clip: 'rajasthan', eyebrow: 'In about twenty seconds', title: 'Every hour, beautifully planned.', body: 'The famous sights at the right time of day, the food locals queue for, and a stay that fits, from first chai to the last star.' },
  { clip: 'kerala', eyebrow: 'And then', title: 'You just go.', body: 'Swap anything, any time. Today’s next stop, directions and your spending travel with you.' },
] as const;

function Layer({ i, progress, children }: { i: number; progress: MotionValue<number>; children: React.ReactNode }) {
  const n = CHAPTERS.length;
  const start = i / n;
  const end = (i + 1) / n;
  // fade in over the first sliver of its third, out over the last; the first is visible from the start
  // keyframe positions must stay inside 0..1 and keep increasing, or the browser rejects the animation
  const at = [Math.max(0, start - 0.06), start + 0.04, end - 0.04, Math.min(1, end + 0.06)];
  const opacity = useTransform(progress, at, [i === 0 ? 1 : 0, 1, 1, i === n - 1 ? 1 : 0]);
  const scale = useTransform(progress, [start, end], [1.08, 1]);
  return <motion.div className="absolute inset-0" style={{ opacity, scale }}>{children}</motion.div>;
}

function Line({ i, progress }: { i: number; progress: MotionValue<number> }) {
  const n = CHAPTERS.length;
  const start = i / n;
  const end = (i + 1) / n;
  const c = CHAPTERS[i];
  const opacity = useTransform(progress, [start, start + 0.08, end - 0.08, end], [i === 0 ? 1 : 0, 1, 1, i === n - 1 ? 1 : 0]);
  const y = useTransform(progress, [start, start + 0.08, end - 0.08, end], [i === 0 ? 0 : 40, 0, 0, i === n - 1 ? 0 : -40]);
  return (
    <motion.div className="absolute inset-x-0 bottom-[14%] mx-auto max-w-6xl px-6 sm:px-8" style={{ opacity, y }}>
      <p className="eyebrow text-[#f5dcaa] [text-shadow:0_2px_16px_rgba(0,0,0,0.6)]">{c.eyebrow}</p>
      <h2 className="display mt-5 max-w-3xl text-[clamp(2.6rem,7vw,6rem)] [text-shadow:0_8px_50px_rgba(0,0,0,0.45)]">{c.title}</h2>
      <p className="mt-6 max-w-xl text-[clamp(1.05rem,1.6vw,1.25rem)] leading-relaxed text-white/75">{c.body}</p>
      {i === n - 1 && <PlanButton variant="light" size="lg" arrow className="mt-9">Plan my trip</PlanButton>}
    </motion.div>
  );
}

function Dots({ progress }: { progress: MotionValue<number> }) {
  return (
    <div className="absolute left-6 top-1/2 hidden -translate-y-1/2 flex-col gap-3 sm:flex" aria-hidden>
      {CHAPTERS.map((c, i) => <Dot key={c.clip} i={i} progress={progress} />)}
    </div>
  );
}

function Dot({ i, progress }: { i: number; progress: MotionValue<number> }) {
  const n = CHAPTERS.length;
  const fill = useTransform(progress, [i / n, (i + 1) / n], ['0%', '100%']);
  return (
    <span className="relative block h-10 w-[3px] overflow-hidden rounded-full bg-white/20">
      <motion.span className="absolute inset-x-0 top-0 block bg-white" style={{ height: fill }} />
    </span>
  );
}

export function Chapters() {
  const ref = useRef<HTMLElement>(null);
  const video = useCanPlayVideo();
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end end'] });

  return (
    <section ref={ref} className="relative h-[320vh] bg-night text-white" aria-label={`How ${GUIDE} works`}>
      <div className="sticky top-0 h-[100svh] overflow-hidden">
        {CHAPTERS.map((c, i) => {
          const clip = CLIPS.find((x) => x.key === c.clip)!;
          return (
            <Layer key={c.clip} i={i} progress={scrollYProgress}>
              {/* eslint-disable-next-line @next/next/no-img-element -- poster under the video */}
              <img src={clip.poster} alt="" loading="lazy" className="absolute inset-0 size-full object-cover" />
              {video && <video src={clip.src} poster={clip.poster} autoPlay muted loop playsInline preload="metadata" className="absolute inset-0 size-full object-cover" />}
            </Layer>
          );
        })}
        {/* cinematic grade: a soft vignette and a floor of shadow under the words */}
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(120%_90%_at_50%_40%,transparent_40%,rgba(0,0,0,0.55)_100%)]" />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-black/10" />
        {CHAPTERS.map((c, i) => <Line key={c.clip} i={i} progress={scrollYProgress} />)}
        <Dots progress={scrollYProgress} />
      </div>
    </section>
  );
}
