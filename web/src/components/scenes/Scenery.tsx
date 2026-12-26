'use client';

import { AnimatePresence, motion, useMotionValue, useSpring, useTransform, type MotionValue } from 'motion/react';
import { useEffect, useState } from 'react';
import { SCENES, type SceneDef } from './catalog';

const CYCLE_MS = 7000;

function ParallaxLayer({ depth, px, py, children }: { depth: number; px: MotionValue<number>; py: MotionValue<number>; children: React.ReactNode }) {
  const x = useTransform(px, (v) => v * depth * -40);
  const y = useTransform(py, (v) => v * depth * -18);
  return <motion.g style={{ x, y }}>{children}</motion.g>;
}

export function SceneArt({ scene, px, py }: { scene: SceneDef; px: MotionValue<number>; py: MotionValue<number> }) {
  const [a, b, c] = scene.sky;
  return (
    <svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 size-full" aria-hidden>
      <defs>
        <linearGradient id={`sky-${scene.id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={a} />
          <stop offset="0.6" stopColor={b} />
          <stop offset="1" stopColor={c} />
        </linearGradient>
        <radialGradient id="sunGlow">
          <stop offset="0" stopColor="#fff2d6" stopOpacity="0.85" />
          <stop offset="1" stopColor="#fff2d6" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="moonGlow">
          <stop offset="0" stopColor="#f6efd9" stopOpacity="0.45" />
          <stop offset="1" stopColor="#f6efd9" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="diyaGlow">
          <stop offset="0" stopColor="#ffc46b" stopOpacity="0.7" />
          <stop offset="1" stopColor="#ffc46b" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="seaShade" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.15" />
          <stop offset="1" stopColor="#000000" stopOpacity="0.35" />
        </linearGradient>
      </defs>
      <rect width="1600" height="900" fill={`url(#sky-${scene.id})`} />
      {scene.layers().map((l, i) => (
        <ParallaxLayer key={i} depth={l.depth} px={px} py={py}>{l.node}</ParallaxLayer>
      ))}
    </svg>
  );
}

/**
 * Hand-drawn, always-moving Indian landscapes that crossfade from one destination to the next.
 * `lock` pins one scene (e.g. the traveller's destination); otherwise it cycles forever.
 */
export function Scenery({ lock, showCaption = true, className = '', captionClassName = 'bottom-6 right-6 sm:bottom-8 sm:right-8', onScene }: {
  lock?: SceneDef | null;
  showCaption?: boolean;
  className?: string;
  captionClassName?: string;
  onScene?: (s: SceneDef) => void;
}) {
  const [index, setIndex] = useState(0);
  const mx = useMotionValue(0);
  const my = useMotionValue(0);
  const px = useSpring(mx, { stiffness: 40, damping: 20 });
  const py = useSpring(my, { stiffness: 40, damping: 20 });

  useEffect(() => {
    const move = (e: PointerEvent) => {
      mx.set(e.clientX / window.innerWidth - 0.5);
      my.set(e.clientY / window.innerHeight - 0.5);
    };
    window.addEventListener('pointermove', move);
    return () => window.removeEventListener('pointermove', move);
  }, [mx, my]);

  useEffect(() => {
    if (lock) return;
    const t = setTimeout(() => setIndex((i) => (i + 1) % SCENES.length), CYCLE_MS);
    return () => clearTimeout(t);
  }, [index, lock]);

  const scene = lock ?? SCENES[index];
  useEffect(() => { onScene?.(scene); }, [scene, onScene]);

  return (
    <div className={`absolute inset-0 overflow-hidden ${className}`}>
      <AnimatePresence initial={false}>
        <motion.div
          key={scene.id}
          className="absolute inset-0"
          initial={{ opacity: 0, scale: 1.12 }}
          animate={{ opacity: 1, scale: 1.02 }}
          exit={{ opacity: 0 }}
          transition={{ opacity: { duration: 1.6, ease: 'easeInOut' }, scale: { duration: CYCLE_MS / 1000 + 2, ease: 'linear' } }}
        >
          <SceneArt scene={scene} px={px} py={py} />
        </motion.div>
      </AnimatePresence>

      {showCaption && (
        <div className={`absolute z-10 items-end gap-5 max-md:hidden md:flex ${captionClassName}`}>
          <AnimatePresence mode="wait">
            <motion.div
              key={scene.id}
              initial={{ opacity: 0, y: 10, filter: 'blur(6px)' }}
              animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
              exit={{ opacity: 0, y: -8, filter: 'blur(6px)' }}
              transition={{ duration: 0.8 }}
              className="text-right text-white [text-shadow:0_1px_18px_rgba(0,0,0,0.35)]"
            >
              <p className="eyebrow text-white/70">{scene.region}</p>
              <p className="mt-1 text-lg font-semibold tracking-tight">{scene.place}</p>
              <p className="serif-accent text-[17px] text-white/85">{scene.line}</p>
            </motion.div>
          </AnimatePresence>
          {!lock && (
            <div className="flex flex-col gap-1.5 pb-1" role="tablist" aria-label="Scenes">
              {SCENES.map((s, i) => (
                <button
                  key={s.id}
                  type="button"
                  role="tab"
                  aria-selected={i === index}
                  aria-label={s.place}
                  onClick={() => setIndex(i)}
                  className="relative h-6 w-1 overflow-hidden rounded-full bg-white/25"
                >
                  {i === index && (
                    <motion.span className="absolute inset-x-0 top-0 bg-white" initial={{ height: '0%' }} animate={{ height: '100%' }} transition={{ duration: CYCLE_MS / 1000, ease: 'linear' }} />
                  )}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
