'use client';

import { AnimatePresence, motion } from 'motion/react';
import { ChevronLeft, ChevronRight, Heart, Volume2, VolumeX } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { mediaUrl, type PostMedia } from '@/lib/social';

/** Instagram keeps frames between 4:5 (tall) and 1.91:1 (wide); the first item sets the frame. */
function frameRatio(m?: PostMedia) {
  if (!m?.width || !m.height) return 1;
  return Math.min(1.91, Math.max(0.8, m.width / m.height));
}

function Video({ m, active }: { m: PostMedia; active: boolean }) {
  const ref = useRef<HTMLVideoElement>(null);
  const [muted, setMuted] = useState(true);
  // play only while at least 60% on screen and the current slide; pause otherwise (saves data and battery)
  useEffect(() => {
    const v = ref.current;
    if (!v) return;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting && active) void v.play().catch(() => {}); else v.pause(); }, { threshold: 0.6 });
    io.observe(v);
    return () => io.disconnect();
  }, [active]);
  return (
    <div className="relative size-full">
      <video ref={ref} src={mediaUrl(m.url) ?? undefined} poster={mediaUrl(m.thumb_url) ?? undefined} muted={muted} loop playsInline preload="metadata" className="size-full object-cover" />
      <button type="button" onClick={(e) => { e.stopPropagation(); setMuted((x) => !x); }} aria-label={muted ? 'Turn sound on' : 'Mute'}
        className="absolute bottom-3 right-3 grid size-8 place-items-center rounded-full bg-black/55 text-white backdrop-blur-sm">
        {muted ? <VolumeX className="size-4" /> : <Volume2 className="size-4" />}
      </button>
    </div>
  );
}

export function MediaCarousel({ media, onDoubleTap, alt }: { media: PostMedia[]; onDoubleTap?: () => void; alt: string }) {
  const [i, setI] = useState(0);
  const [burst, setBurst] = useState(0);
  const track = useRef<HTMLDivElement>(null);
  const lastTap = useRef(0);
  const go = (n: number) => {
    const el = track.current;
    if (!el) return;
    const k = Math.max(0, Math.min(media.length - 1, n));
    el.scrollTo({ left: k * el.clientWidth, behavior: 'smooth' });
  };
  function tap() {
    const t = Date.now();
    if (t - lastTap.current < 300) { onDoubleTap?.(); setBurst((b) => b + 1); }
    lastTap.current = t;
  }
  return (
    <div className="group relative overflow-hidden bg-surface-2" style={{ aspectRatio: String(frameRatio(media[0])) }}>
      <div ref={track} onClick={tap} onScroll={(e) => setI(Math.round(e.currentTarget.scrollLeft / e.currentTarget.clientWidth))}
        className="flex size-full snap-x snap-mandatory overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {media.map((m, k) => (
          <div key={k} className="relative size-full shrink-0 snap-center">
            {m.kind === 'video' && m.url
              ? <Video m={m} active={k === i} />
              : m.url || m.thumb_url
                // eslint-disable-next-line @next/next/no-img-element -- processed WebP from our media store
                ? <img src={mediaUrl(m.url ?? m.thumb_url) ?? undefined} alt={k === 0 ? alt : ''} loading="lazy" decoding="async" className="size-full object-cover" draggable={false} />
                : <div className="grid size-full place-items-center text-sm text-ink-3">Processing…</div>}
          </div>
        ))}
      </div>
      <AnimatePresence>
        {burst > 0 && (
          <motion.span key={burst} className="pointer-events-none absolute inset-0 grid place-items-center"
            initial={{ opacity: 0, scale: 0.4 }} animate={{ opacity: [0, 1, 1, 0], scale: [0.4, 1.15, 1, 1.05] }} transition={{ duration: 0.9, times: [0, 0.2, 0.7, 1] }}>
            <Heart className="size-24 fill-white text-white drop-shadow-[0_8px_30px_rgba(0,0,0,0.35)]" />
          </motion.span>
        )}
      </AnimatePresence>
      {media.length > 1 && (
        <>
          <span className="absolute right-3 top-3 rounded-full bg-black/55 px-2.5 py-1 text-xs font-medium text-white tabular-nums">{i + 1}/{media.length}</span>
          {i > 0 && <button type="button" onClick={() => go(i - 1)} aria-label="Previous" className="absolute left-2 top-1/2 hidden size-8 -translate-y-1/2 place-items-center rounded-full bg-white/85 text-ink shadow opacity-0 transition-opacity group-hover:opacity-100 sm:grid"><ChevronLeft className="size-4" /></button>}
          {i < media.length - 1 && <button type="button" onClick={() => go(i + 1)} aria-label="Next" className="absolute right-2 top-1/2 hidden size-8 -translate-y-1/2 place-items-center rounded-full bg-white/85 text-ink shadow opacity-0 transition-opacity group-hover:opacity-100 sm:grid"><ChevronRight className="size-4" /></button>}
          <div className="absolute inset-x-0 bottom-2 flex justify-center gap-1" aria-hidden>
            {media.map((_, k) => <span key={k} className={`size-1.5 rounded-full transition-colors ${k === i ? 'bg-white' : 'bg-white/45'}`} />)}
          </div>
        </>
      )}
    </div>
  );
}
