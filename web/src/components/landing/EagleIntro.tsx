'use client';

import { AnimatePresence, motion } from 'motion/react';
import { Volume2, VolumeX } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { canPlayVideo } from '@/lib/clips';
import { PLACES, type PlacePhoto } from '@/lib/places';
import { KenBurns } from '../media/KenBurns';

/* ------------------------------------------------------------------------------------------------
 * The landing page's opening film, cut like an editor would:
 *   1. "Flight" - a real eagle soaring over sunlit peaks, then the close-up: it looks right at you.
 *   2. "Strike" - it drops to the water and takes exactly what it came for (the budget-fit metaphor).
 *   3. "Journey" - fast whip-cuts across India's landscapes with big place titles.
 * Plays once per visit, can be skipped, and never plays for people who ask for reduced motion or to
 * save data (they go straight to the page). If the film can't play, the montage runs on its own.
 * ---------------------------------------------------------------------------------------------- */

const FILM = { src: '/media/clips/eagle-intro.mp4', poster: '/media/clips/eagle-intro.jpg', maxMs: 12_000 } as const;
const SHOTS = { journeyEach: 920 } as const; // each place holds long enough to read its name
// captions laid over the film, in seconds of the film
const CAPTIONS = [
  { from: 0.7, to: 2.9, text: 'Rise above the guesswork.' },
  { from: 3.4, to: 5.3, text: 'See every option, clearly.' },
  { from: 6.4, to: 9.0, text: 'Take exactly what fits.' },
];
const MONTAGE = ['ladakh', 'agra', 'jaipur', 'goa', 'kerala', 'varanasi']
  .map((k) => PLACES.find((p) => p.key === k))
  .filter((p): p is PlacePhoto => !!p);
const SEEN_KEY = 'wander.intro.seen';

/* 1 + 2 ------------------------------------------------------------------------------------------ */
const SOUND_KEY = 'wander.intro.sound';

function soundWanted(): boolean {
  try { return window.localStorage.getItem(SOUND_KEY) !== 'off'; } catch { return true; }
}

function Film({ onEnd }: { onEnd: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [t, setT] = useState(0);
  // 'on' = playing with sound; 'blocked' = the browser wouldn't allow sound yet (tap to turn it on);
  // 'off' = the visitor muted it
  const [sound, setSound] = useState<'on' | 'blocked' | 'off'>('blocked');
  useEffect(() => {
    const v = video.current;
    if (!v) return;
    const muted = () => { v.muted = true; return v.play(); };
    if (soundWanted()) {
      v.muted = false;
      // most browsers refuse sound until the visitor has tapped something: play muted, offer the sound
      v.play().then(() => setSound('on')).catch(() => muted().then(() => setSound('blocked')).catch(() => onEnd()));
    } else {
      muted().then(() => setSound('off')).catch(() => onEnd());
    }
    const guard = setTimeout(onEnd, FILM.maxMs); // a stalled download never traps anyone in the intro
    return () => clearTimeout(guard);
  }, [onEnd]);
  // Browsers only allow sound after the visitor's first tap, click or key press. Whatever they touch
  // first during the film (not just the button) brings the sound in - unless they chose "off" before.
  useEffect(() => {
    if (sound !== 'blocked') return;
    const unmute = (e: Event) => {
      const v = video.current;
      if (!v || (e.target instanceof Element && e.target.closest('button[aria-pressed]'))) return; // the button handles itself
      v.muted = false;
      void v.play().catch(() => {});
      setSound('on');
    };
    const opts = { capture: true } as const;
    window.addEventListener('pointerdown', unmute, opts);
    window.addEventListener('keydown', unmute, opts);
    return () => { window.removeEventListener('pointerdown', unmute, opts); window.removeEventListener('keydown', unmute, opts); };
  }, [sound]);
  function toggleSound() {
    const v = video.current;
    if (!v) return;
    const on = sound !== 'on';
    v.muted = !on;
    if (on) void v.play().catch(() => {});
    setSound(on ? 'on' : 'off');
    try { window.localStorage.setItem(SOUND_KEY, on ? 'on' : 'off'); } catch { /* fine */ }
  }
  const caption = CAPTIONS.find((c) => t >= c.from && t < c.to);
  return (
    <motion.div className="absolute inset-0 overflow-hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.25 } }}>
      <motion.video ref={video} src={FILM.src} poster={FILM.poster} muted playsInline preload="auto" onEnded={onEnd} onError={onEnd}
        onTimeUpdate={(e) => setT(e.currentTarget.currentTime)}
        className="absolute inset-0 size-full object-cover"
        initial={{ scale: 1.06 }} animate={{ scale: 1 }} transition={{ duration: 10, ease: 'linear' }} />
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_55%,rgba(0,0,0,0.45))]" />
      <AnimatePresence mode="wait">
        {caption && (
          <motion.p key={caption.text} className="display absolute bottom-[16%] left-[7%] max-w-[16ch] text-[clamp(2.2rem,6vw,5rem)] leading-[0.95] text-white [text-shadow:0_6px_40px_rgba(0,0,0,0.55)]"
            initial={{ opacity: 0, y: 18, filter: 'blur(8px)' }} animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }} exit={{ opacity: 0, y: -10, filter: 'blur(6px)' }}
            transition={{ duration: 0.45, ease: 'easeOut' }}>
            {caption.text}
          </motion.p>
        )}
      </AnimatePresence>
      <button type="button" onClick={toggleSound} aria-pressed={sound === 'on'}
        className="absolute bottom-[calc(6vh+16px)] left-5 z-10 flex items-center gap-2 rounded-full bg-white/15 px-4 py-2 text-[13px] font-medium text-white ring-1 ring-white/25 backdrop-blur-md transition-colors hover:bg-white/25">
        {sound === 'on' ? <><Volume2 className="size-4" />Sound on</> : <><VolumeX className="size-4" />{sound === 'blocked' ? 'Tap for sound' : 'Sound off'}</>}
      </button>
    </motion.div>
  );
}

/* 3 ---------------------------------------------------------------------------------------------- */
function Journey({ index }: { index: number }) {
  const photo = MONTAGE[index];
  if (!photo) return null;
  const dir = index % 2 ? -1 : 1;
  return (
    <motion.div className="absolute inset-0 overflow-hidden"
      initial={{ x: `${dir * 30}%`, filter: 'blur(14px)', opacity: 0.4 }}
      animate={{ x: '0%', filter: 'blur(0px)', opacity: 1 }}
      exit={{ x: `${-dir * 30}%`, filter: 'blur(14px)', opacity: 0, transition: { duration: 0.18, ease: 'easeIn' } }}
      transition={{ duration: 0.22, ease: 'easeOut' }}>
      <KenBurns photo={photo} duration={SHOTS.journeyEach / 1000 + 1.2} priority />
      <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-transparent to-black/20" />
      <motion.div className="absolute bottom-[14%] left-[7%] text-white" initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.08, duration: 0.3 }}>
        <p className="text-[clamp(0.8rem,1.4vw,1rem)] uppercase tracking-[0.3em] text-white/75">{photo.region}</p>
        <p className="display text-[clamp(3rem,10vw,8rem)] leading-[0.95] [text-shadow:0_6px_40px_rgba(0,0,0,0.45)]">{photo.place}</p>
      </motion.div>
    </motion.div>
  );
}

function shouldPlay(): boolean {
  if (typeof window === 'undefined') return false;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
  try { return !window.sessionStorage.getItem(SEEN_KEY); } catch { return true; }
}

export function useIntro() {
  // read once on the first render; the landing page only shows after sign-in state is known (in the browser)
  const [playing, setPlaying] = useState<boolean>(shouldPlay);
  const done = useCallback(() => {
    try { window.sessionStorage.setItem(SEEN_KEY, '1'); } catch { /* fine */ }
    setPlaying(false);
  }, []);
  return { playing, done };
}

export function EagleIntro({ onDone }: { onDone: () => void }) {
  // 0 = the film; 1.. = journey scenes, then out
  const [step, setStep] = useState(() => (canPlayVideo() ? 0 : 1));
  const last = MONTAGE.length;
  const filmDone = useCallback(() => setStep((s) => (s === 0 ? 1 : s)), []);

  useEffect(() => {
    if (step === 0) return; // the film moves on by itself when it ends
    const t = setTimeout(() => (step >= last ? onDone() : setStep((s) => s + 1)), SHOTS.journeyEach);
    return () => clearTimeout(t);
  }, [step, last, onDone]);

  // no scrolling under the film; Escape skips
  useEffect(() => {
    const root = document.documentElement;
    const before = root.style.overflow;
    root.style.overflow = 'hidden';
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') onDone(); };
    window.addEventListener('keydown', key);
    return () => { root.style.overflow = before; window.removeEventListener('keydown', key); };
  }, [onDone]);

  return (
    <motion.div className="fixed inset-0 z-[200] bg-black" initial={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.6, ease: 'easeInOut' } }}
      role="presentation" aria-label="Opening animation">
      <AnimatePresence mode="sync">
        {step === 0 && <Film key="film" onEnd={filmDone} />}
        {step >= 1 && <Journey key={`j${step}`} index={step - 1} />}
      </AnimatePresence>
      {/* letterbox bars: it reads as film, not a web animation */}
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[6vh] bg-black" />
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-[6vh] bg-black" />
      <button type="button" onClick={onDone}
        className="absolute bottom-[calc(6vh+16px)] right-5 rounded-full bg-white/15 px-4 py-2 text-[13px] font-medium text-white ring-1 ring-white/25 backdrop-blur-md transition-colors hover:bg-white/25">
        Skip intro
      </button>
    </motion.div>
  );
}
