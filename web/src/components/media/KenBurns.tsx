'use client';

import { AnimatePresence, motion } from 'motion/react';
import { useEffect, useState } from 'react';
import { clipForPhoto, CLIPS, useCanPlayVideo, type Clip } from '@/lib/clips';
import { photoFor, PLACES, type PlacePhoto } from '@/lib/places';

/** Each photo gets its own slow camera move - a push-in, a drift left, a rise - so a still reads as footage. */
const MOVES = [
  { from: { scale: 1.04, x: '0%', y: '0%' }, to: { scale: 1.16, x: '-2%', y: '-1.5%' } },
  { from: { scale: 1.14, x: '2.5%', y: '0%' }, to: { scale: 1.06, x: '-2.5%', y: '0%' } },
  { from: { scale: 1.1, x: '0%', y: '2%' }, to: { scale: 1.18, x: '1%', y: '-2%' } },
  { from: { scale: 1.18, x: '-2%', y: '-1%' }, to: { scale: 1.06, x: '1.5%', y: '1%' } },
];

function moveFor(key: string) {
  let h = 0;
  for (const c of key) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return MOVES[h % MOVES.length];
}

/** One photograph, slowly filmed. `duration` is the length of the camera move in seconds. */
export function KenBurns({ photo, duration = 14, priority = false, className = '' }: { photo: PlacePhoto; duration?: number; priority?: boolean; className?: string }) {
  const m = moveFor(photo.key);
  return (
    <div className={`absolute inset-0 overflow-hidden ${className}`}>
      <motion.img
        src={photo.src}
        srcSet={`${photo.small} 1080w, ${photo.src} ${photo.width}w`}
        sizes="100vw"
        decoding="async"
        alt=""
        draggable={false}
        fetchPriority={priority ? 'high' : 'auto'}
        initial={m.from}
        animate={m.to}
        transition={{ duration, ease: 'linear' }}
        className="absolute inset-0 size-full object-cover will-change-transform"
      />
    </div>
  );
}

/** Crossfading places, each with its own camera move, for big backgrounds. */
export function PhotoReel({ keys, every = 7, showCaption = true, captionClassName = 'bottom-6 right-6', onPhoto }: {
  keys?: string[];
  every?: number;
  showCaption?: boolean;
  captionClassName?: string;
  onPhoto?: (p: PlacePhoto) => void;
}) {
  const list = keys ? keys.map((k) => PLACES.find((p) => p.key === k)).filter((p): p is PlacePhoto => !!p) : PLACES;
  const [i, setI] = useState(0);
  const photo = list[i % list.length];

  useEffect(() => {
    if (list.length < 2) return;
    const t = setTimeout(() => setI((n) => n + 1), every * 1000);
    return () => clearTimeout(t);
  }, [i, every, list.length]);

  useEffect(() => { if (photo) onPhoto?.(photo); }, [photo, onPhoto]);

  // warm the next photo so the crossfade never shows a blank
  useEffect(() => {
    const next = list[(i + 1) % list.length];
    if (next) { const im = new Image(); im.src = next.src; }
  }, [i, list]);

  if (!photo) return null;
  return (
    <div className="absolute inset-0 overflow-hidden bg-night" aria-hidden={!showCaption}>
      <AnimatePresence initial={false}>
        <motion.div key={`${photo.key}-${i}`} className="absolute inset-0" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 1.6, ease: 'easeInOut' }}>
          <KenBurns photo={photo} duration={every + 2} priority={i === 0} />
        </motion.div>
      </AnimatePresence>
      {showCaption && (
        <AnimatePresence mode="wait">
          <motion.div key={photo.key} className={`absolute z-10 text-right text-white ${captionClassName}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.8 }}>
            <p className="text-[11px] uppercase tracking-[0.22em] text-white/60">{photo.region}</p>
            <p className="text-[15px] font-medium tracking-tight">{photo.place}</p>
          </motion.div>
        </AnimatePresence>
      )}
    </div>
  );
}

/** One real clip, muted and inline. If it can't load, its poster frame stays on screen instead. */
export function ClipVideo({ clip, loop = true, onEnded, priority = false }: { clip: Clip; loop?: boolean; onEnded?: () => void; priority?: boolean }) {
  const [failed, setFailed] = useState(false);
  return (
    <div className="absolute inset-0 overflow-hidden">
      {/* eslint-disable-next-line @next/next/no-img-element -- the still under the video, shown at once and if it fails */}
      <img src={clip.poster} alt="" fetchPriority={priority ? 'high' : 'auto'} className="absolute inset-0 size-full object-cover" />
      {!failed && (
        <video
          src={clip.src}
          poster={clip.poster}
          autoPlay
          muted
          playsInline
          loop={loop}
          preload={priority ? 'auto' : 'metadata'}
          onEnded={onEnded}
          onError={() => setFailed(true)}
          className="absolute inset-0 size-full object-cover"
        />
      )}
    </div>
  );
}

/** Real clips one after another with crossfades - the landing page's moving background. Falls back to photos. */
export function ClipReel({ showCaption = true, captionClassName = 'bottom-6 right-6' }: { showCaption?: boolean; captionClassName?: string }) {
  const video = useCanPlayVideo();
  const [i, setI] = useState(0);
  const clip = CLIPS[i % CLIPS.length];

  // move on a moment before the clip ends, so the crossfade covers its last frames
  useEffect(() => {
    if (!video) return;
    const t = setTimeout(() => setI((n) => n + 1), Math.max(clip.seconds - 1, 3) * 1000);
    return () => clearTimeout(t);
  }, [i, clip.seconds, video]);

  // start fetching the next clip's poster so the cut never shows black
  useEffect(() => {
    if (!video) return;
    const next = CLIPS[(i + 1) % CLIPS.length];
    const im = new Image(); im.src = next.poster;
  }, [i, video]);

  if (!video) return <PhotoReel showCaption={showCaption} captionClassName={captionClassName} />;
  return (
    <div className="absolute inset-0 overflow-hidden bg-night">
      <AnimatePresence initial={false}>
        <motion.div key={`${clip.key}-${i}`} className="absolute inset-0" initial={{ opacity: 0, scale: 1.04 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} transition={{ duration: 1.2, ease: 'easeInOut' }}>
          <ClipVideo clip={clip} loop={false} priority={i === 0} />
        </motion.div>
      </AnimatePresence>
      {showCaption && (
        <AnimatePresence mode="wait">
          <motion.div key={clip.key} className={`absolute z-10 text-right text-white ${captionClassName}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.8 }}>
            <p className="text-[11px] uppercase tracking-[0.22em] text-white/60">{clip.region}</p>
            <p className="text-[15px] font-medium tracking-tight">{clip.place}</p>
          </motion.div>
        </AnimatePresence>
      )}
    </div>
  );
}

/** The backdrop for a trip: a real clip of its destination if we have one, else its photo slowly filmed,
 *  else a reel of places. */
export function DestinationBackdrop({ destination }: { destination?: string | null }) {
  const video = useCanPlayVideo();
  const photo = photoFor(destination);
  const clip = clipForPhoto(photo?.key);
  if (clip && video) return <ClipVideo clip={clip} priority />;
  if (!photo) return <PhotoReel showCaption={false} every={8} />;
  return <KenBurns photo={photo} duration={30} priority />;
}

/** A looping clip used as atmosphere behind content (poster only for reduced motion / data saver). */
export function ClipBackground({ clipKey }: { clipKey: string }) {
  const video = useCanPlayVideo();
  const clip = CLIPS.find((c) => c.key === clipKey);
  if (!clip) return null;
  return (
    <div className="absolute inset-0 overflow-hidden">
      {/* eslint-disable-next-line @next/next/no-img-element -- poster under the video */}
      <img src={clip.poster} alt="" loading="lazy" className="absolute inset-0 size-full object-cover" />
      {video && <video src={clip.src} poster={clip.poster} autoPlay muted loop playsInline preload="metadata" className="absolute inset-0 size-full object-cover" />}
    </div>
  );
}
