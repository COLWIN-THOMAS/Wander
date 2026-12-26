'use client';

import { motion, useScroll, useTransform, type MotionValue } from 'motion/react';
import { useRef } from 'react';

const EASE = [0.16, 1, 0.3, 1] as const;

/** Words slide up from behind a mask, one after another. `accent` words render in the italic serif. */
export function RevealWords({
  text, accent = [], delay = 0, stagger = 0.06, className = '', inView = false,
}: { text: string; accent?: string[]; delay?: number; stagger?: number; className?: string; inView?: boolean }) {
  const words = text.split(' ');
  const trigger = inView
    ? { initial: 'hidden' as const, whileInView: 'show' as const, viewport: { once: true, margin: '-10% 0px' } }
    : { initial: 'hidden' as const, animate: 'show' as const };
  return (
    <motion.span {...trigger} className={className} aria-label={text}>
      {words.map((w, i) => (
        <span key={i} aria-hidden className="inline-block overflow-hidden pb-[0.12em] -mb-[0.12em] align-bottom">
          <motion.span
            className={`inline-block ${accent.includes(w.replace(/[.,!?]/g, '')) ? 'serif-accent pr-[0.06em]' : ''}`}
            variants={{ hidden: { y: '110%' }, show: { y: '0%' } }}
            transition={{ duration: 1.1, ease: EASE, delay: delay + i * stagger }}
          >
            {w}
          </motion.span>
          {i < words.length - 1 && ' '}
        </span>
      ))}
    </motion.span>
  );
}

/** Fade + lift into view once, for blocks of content. */
export function FadeUp({
  children, delay = 0, className = '', y = 24,
}: { children: React.ReactNode; delay?: number; className?: string; y?: number }) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: '-8% 0px' }}
      transition={{ duration: 1, ease: EASE, delay }}
    >
      {children}
    </motion.div>
  );
}

function ScrollWord({ word, progress, range }: { word: string; progress: MotionValue<number>; range: [number, number] }) {
  const opacity = useTransform(progress, range, [0.14, 1]);
  return (
    <motion.span style={{ opacity }} className="inline">
      {word}{' '}
    </motion.span>
  );
}

/** Apple-style paragraph whose words light up as the reader scrolls through it. */
export function ScrollWords({ text, className = '' }: { text: string; className?: string }) {
  const ref = useRef<HTMLParagraphElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start 0.85', 'end 0.45'] });
  const words = text.split(' ');
  return (
    <p ref={ref} className={className}>
      {words.map((w, i) => (
        <ScrollWord key={i} word={w} progress={scrollYProgress} range={[i / words.length, (i + 1) / words.length]} />
      ))}
    </p>
  );
}
