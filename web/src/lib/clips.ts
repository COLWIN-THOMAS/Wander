import { useSyncExternalStore } from 'react';

/** Short real video clips (from Canva's free library, trimmed and compressed for the web: 0.6-1.2 MB each).
 *  `photo` links a clip to the place photo used for the same destination, so trip pages can show it. */
export type Clip = { key: string; src: string; poster: string; place: string; region: string; photo?: string; seconds: number };

export const CLIPS: Clip[] = [
  { key: 'taj-mahal', src: '/media/clips/taj-mahal.mp4', poster: '/media/clips/taj-mahal.jpg', place: 'Taj Mahal', region: 'Agra', photo: 'agra', seconds: 8 },
  { key: 'goa', src: '/media/clips/goa.mp4', poster: '/media/clips/goa.jpg', place: 'Goa', region: 'Konkan coast', photo: 'goa', seconds: 8 },
  { key: 'varanasi', src: '/media/clips/varanasi.mp4', poster: '/media/clips/varanasi.jpg', place: 'The ghats', region: 'Varanasi', photo: 'varanasi', seconds: 8 },
  { key: 'ladakh', src: '/media/clips/ladakh.mp4', poster: '/media/clips/ladakh.jpg', place: 'Ladakh', region: 'Himalaya', photo: 'ladakh', seconds: 8 },
  { key: 'rajasthan', src: '/media/clips/rajasthan.mp4', poster: '/media/clips/rajasthan.jpg', place: 'Old forts', region: 'Rajasthan', seconds: 5.6 },
  { key: 'kerala', src: '/media/clips/kerala.mp4', poster: '/media/clips/kerala.jpg', place: 'The backwaters', region: 'Kerala', photo: 'kerala', seconds: 6 },
];

/** The clip for a place photo key (e.g. 'agra' -> the Taj Mahal clip), if there is one. */
export function clipForPhoto(photoKey?: string | null): Clip | null {
  return (photoKey && CLIPS.find((c) => c.photo === photoKey)) || null;
}

/** Video only where it'll play well: not for people who asked for less motion or to save data. */
export function canPlayVideo(): boolean {
  if (typeof window === 'undefined') return false;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
  const conn = (navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }).connection;
  return !(conn?.saveData || conn?.effectiveType === 'slow-2g' || conn?.effectiveType === '2g');
}

const noop = () => () => {};

/** Whether to play video, safe for server rendering: the server (and the first paint) assume "no", the
 *  browser switches to "yes" right after loading if the visitor's settings allow it - no hydration mismatch. */
export function useCanPlayVideo(): boolean {
  return useSyncExternalStore(noop, canPlayVideo, () => false);
}
