'use client';

import { AnimatePresence, motion } from 'motion/react';
import { useEffect, useState } from 'react';
import { BRAND } from '@/lib/brand';

const KEY = 'wander.greeted';
const EASE = [0.76, 0, 0.24, 1] as const;

function alreadyGreeted() {
  try { return window.sessionStorage.getItem(KEY) === '1'; } catch { return false; }
}

/** Full-screen "Hello, name." moment, shown once per browser session, then the curtain lifts. */
export function WelcomeIntro({ name }: { name: string }) {
  // Only ever mounted client-side, after the session check, so reading storage here is safe.
  const [show, setShow] = useState(() => !alreadyGreeted());

  useEffect(() => {
    if (!show) return;
    try { window.sessionStorage.setItem(KEY, '1'); } catch { /* ignore */ }
    const t = setTimeout(() => setShow(false), 3000);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- run once on mount; later `show` changes must not re-arm the timer
  }, []);

  return (
    <AnimatePresence>
      {show && (
        <motion.div
          key="intro"
          onClick={() => setShow(false)}
          initial={{ clipPath: 'inset(0 0 0% 0)' }}
          exit={{ clipPath: 'inset(0 0 100% 0)' }}
          transition={{ duration: 1.1, ease: EASE }}
          className="grain fixed inset-0 z-[100] grid cursor-pointer place-items-center bg-night text-white"
          role="status"
        >
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(50%_50%_at_50%_50%,rgba(31,77,60,0.5),transparent_70%)]" />
          <div className="relative text-center">
            <h1 className="display text-[clamp(3.6rem,12vw,10rem)]">
              <span className="inline-block overflow-hidden pb-[0.1em] align-bottom">
                <motion.span className="inline-block" initial={{ y: '110%' }} animate={{ y: 0 }} transition={{ duration: 1.1, ease: [0.16, 1, 0.3, 1], delay: 0.15 }}>
                  Hello,&nbsp;
                </motion.span>
              </span>
              <span className="inline-block overflow-hidden pb-[0.1em] align-bottom">
                <motion.span className="serif-accent inline-block text-sand" initial={{ y: '110%' }} animate={{ y: 0 }} transition={{ duration: 1.1, ease: [0.16, 1, 0.3, 1], delay: 0.32 }}>
                  {name}.
                </motion.span>
              </span>
            </h1>
            <motion.p initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 1, duration: 0.9 }} className="mt-6 text-lg text-white/60">
              Welcome to {BRAND}. Let&apos;s go somewhere.
            </motion.p>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
